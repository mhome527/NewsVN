"""Chuyển tin thành giọng đọc bằng Google Cloud Text-to-Speech (Gemini TTS).

Xác thực bằng service account JSON (mặc định data/newsai.json, đổi bằng biến
môi trường GOOGLE_TTS_CREDENTIALS). Âm thanh được cache trong data/tts/ nên
mỗi bài chỉ gọi Google một lần.
"""
import base64
import hashlib
import os
import threading
from pathlib import Path

import requests
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2 import service_account

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")
CACHE_DIR = BASE / "data" / "tts"
CRED_PATH = Path(os.environ.get("GOOGLE_TTS_CREDENTIALS", BASE / "data" / "newsai.json"))
API_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"

LANG_CODES = {"vi": "vi-vn", "ja": "ja-jp"}
LANGS = tuple(LANG_CODES)

VOICE = {
    "modelName": os.environ.get("TTS_MODEL", "gemini-3.1-flash-tts-preview"),
    "name": os.environ.get("TTS_VOICE", "Achernar"),
}
PROMPT = os.environ.get("TTS_PROMPT", "Read aloud in a warm, welcoming tone.")
MAX_TEXT_BYTES = 3800  # giới hạn của API là 4000 byte cho phần text

_creds = None
_lock = threading.Lock()


class TTSError(Exception):
    pass


def _token():
    global _creds
    with _lock:
        if _creds is None:
            if not CRED_PATH.exists():
                raise TTSError(f"Không tìm thấy file key: {CRED_PATH}")
            _creds = service_account.Credentials.from_service_account_file(
                CRED_PATH, scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not _creds.valid:
            _creds.refresh(Request())
        return _creds.token


def article_text(a, lang="vi"):
    if lang == "ja":
        title = a["title_ja"] or a["title"]
        summary = a["summary_ja"] or a["summary"] or ""
    else:
        title = a["title_vi"] or a["title"]
        summary = a["summary_vi"] or a["summary"] or ""
    text = f"{title}. {summary}".strip()
    return _truncate(text)


def _truncate(text):
    """Cắt theo byte, ưu tiên dừng ở cuối câu."""
    raw = text.encode("utf-8")
    if len(raw) <= MAX_TEXT_BYTES:
        return text
    cut = raw[:MAX_TEXT_BYTES].decode("utf-8", errors="ignore")
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > 0 else cut


def audio_path(article, lang="vi"):
    text = article_text(article, lang)
    # tiếng Việt giữ nguyên cách đặt tên cũ để dùng lại cache đã có
    seed = f"{VOICE['name']}|{PROMPT}|{text}" if lang == "vi" else f"{lang}|{VOICE['name']}|{PROMPT}|{text}"
    key = hashlib.sha1(seed.encode()).hexdigest()[:10]
    tag = "" if lang == "vi" else f"{lang}-"
    return CACHE_DIR / f"{article['id']}-{tag}{key}.mp3", text


def get_audio(article, lang="vi"):
    """Trả về đường dẫn file mp3 của bài theo ngôn ngữ (tạo mới nếu chưa có cache)."""
    if lang not in LANG_CODES:
        raise TTSError(f"Ngôn ngữ không hỗ trợ: {lang}")
    path, text = audio_path(article, lang)
    if path.exists():
        return path
    body = {
        "input": {"prompt": PROMPT, "text": text},
        "voice": {"languageCode": LANG_CODES[lang], **VOICE},
        "audioConfig": {"audioEncoding": "MP3", "pitch": 0, "speakingRate": 1},
    }
    try:
        r = requests.post(API_URL, json=body, timeout=90,
                          headers={"Authorization": f"Bearer {_token()}"})
    except requests.RequestException as e:
        raise TTSError(f"Lỗi mạng khi gọi Google TTS: {e}") from e
    if r.status_code != 200:
        raise TTSError(f"Google TTS trả về {r.status_code}: {r.text[:300]}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(base64.b64decode(r.json()["audioContent"]))
    tmp.replace(path)
    return path


def delete_cached(article_id):
    for f in CACHE_DIR.glob(f"{article_id}-*.*"):
        f.unlink(missing_ok=True)
