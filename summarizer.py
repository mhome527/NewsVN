"""Dịch và tóm tắt bài viết sang tiếng Việt VÀ tiếng Nhật bằng Gemini API.

Cần biến môi trường GEMINI_API_KEY. Nếu thiếu, bước tóm tắt được bỏ qua
và web hiển thị nội dung gốc; lần chạy sau có key sẽ tóm tắt bù.
"""
import json
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from database import get_conn, init_db

load_dotenv()

# Model chính + các model dự phòng (dùng khi model chính bị quá tải liên tục).
# Đổi bằng GEMINI_MODEL / GEMINI_FALLBACK_MODELS (cách nhau bằng dấu phẩy) trong .env.
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
FALLBACK_MODELS = [
    m.strip()
    for m in os.environ.get("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash").split(",")
    if m.strip() and m.strip() != MODEL
]
MODELS = [MODEL, *FALLBACK_MODELS]
BATCH_SIZE = 10
MAX_PER_RUN = 40

SYSTEM_PROMPT = (
    "Bạn là biên tập viên tin công nghệ song ngữ Việt - Nhật. Với mỗi bài báo "
    "(tiếng Anh hoặc tiếng Nhật) được cung cấp, hãy tạo HAI bản: "
    "(1) tiêu đề tiếng Việt tự nhiên + tóm tắt tiếng Việt 2-3 câu, dễ hiểu với độc giả phổ thông; "
    "(2) タイトルと要約を自然な日本語で（要約は2〜3文）。"
    "Hai bản tóm tắt phải cùng nội dung. Giữ nguyên tên riêng, tên sản phẩm, tên công ty."
)


class ArticleSummary(BaseModel):
    id: int
    title_vi: str
    summary_vi: str
    title_ja: str
    summary_ja: str


class SummaryBatch(BaseModel):
    articles: list[ArticleSummary]


def pending_articles(conn, limit=MAX_PER_RUN):
    return conn.execute(
        """SELECT id, title, summary, source FROM articles WHERE summary_vi IS NULL OR summary_ja IS NULL
           ORDER BY published_at DESC, id DESC LIMIT ?""",
        (limit,),
    ).fetchall()


RETRY_DELAYS = (5, 20)  # giây; thử lại mỗi model khi Gemini quá tải (503) hoặc bị giới hạn (429)
RETRYABLE = (429, 500, 503)

# Model đang dùng trong lần chạy này. Khi chuyển sang model dự phòng thì giữ nguyên
# cho các lô sau, tránh mỗi lô lại chờ thử lại model chính.
_current = 0


def summarize_batch(client, rows):
    global _current
    last_error = None
    while _current < len(MODELS):
        model = MODELS[_current]
        for delay in (*RETRY_DELAYS, None):
            try:
                return _summarize_batch(client, rows, model)
            except errors.APIError as e:
                if e.code not in RETRYABLE:
                    raise
                last_error = e
                if delay is None:
                    break
                print(f"  [thử lại {model} sau {delay}s] Gemini {e.code}")
                time.sleep(delay)
        _current += 1
        if _current < len(MODELS):
            print(f"  [CHUYỂN MODEL] {model} quá tải -> {MODELS[_current]}")
    raise last_error


def _summarize_batch(client, rows, model):
    payload = [
        {"id": r["id"], "source": r["source"], "title": r["title"], "summary": r["summary"] or ""}
        for r in rows
    ]
    response = client.models.generate_content(
        model=model,
        contents=(
            "Dịch tiêu đề và tóm tắt các bài báo sau sang tiếng Việt và tiếng Nhật. "
            "Trả về đúng id của từng bài:\n\n"
            + json.dumps(payload, ensure_ascii=False, indent=2)
        ),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=SummaryBatch,
        ),
    )
    return response.parsed.articles


def summarize_pending():
    init_db()
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("[BỎ QUA] Chưa đặt GEMINI_API_KEY — không tóm tắt tiếng Việt.")
        return

    client = genai.Client(api_key=api_key)
    with get_conn() as conn:
        rows = pending_articles(conn)
        if not rows:
            print("[OK] Không có bài nào cần tóm tắt.")
            return
        print(f"Tóm tắt {len(rows)} bài bằng Gemini ({' -> '.join(MODELS)})...")

        done = 0
        for i in range(0, len(rows), BATCH_SIZE):
            batch = rows[i : i + BATCH_SIZE]
            try:
                results = summarize_batch(client, batch)
            except errors.APIError as e:
                print(f"[LỖI] Gemini API: {e}")
                break
            valid_ids = {r["id"] for r in batch}
            for item in results:
                if item.id not in valid_ids:
                    continue
                # COALESCE: bài đã có bản tiếng Việt thì giữ nguyên, chỉ bổ sung tiếng Nhật
                conn.execute(
                    """UPDATE articles SET
                         title_vi = COALESCE(title_vi, ?), summary_vi = COALESCE(summary_vi, ?),
                         title_ja = ?, summary_ja = ?
                       WHERE id = ?""",
                    (item.title_vi, item.summary_vi, item.title_ja, item.summary_ja, item.id),
                )
                done += 1
            conn.commit()
            print(f"  ... {done}/{len(rows)} bài")

        print(f"[OK] Đã tóm tắt {done} bài.")


if __name__ == "__main__":
    summarize_pending()
