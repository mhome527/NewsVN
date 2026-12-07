# 📡 Tin Công Nghệ Hàng Ngày

Website tổng hợp tin công nghệ mới nhất mỗi ngày từ các nguồn RSS **tiếng Anh và tiếng Nhật**. **Gemini API** dịch tiêu đề và tóm tắt nội dung sang **tiếng Việt và tiếng Nhật** (hiển thị song song hai cột, kèm link bài gốc), có thể **nghe đọc** từng bản bằng giọng Google Cloud TTS. Tin lưu vào SQLite để xem lại theo từng ngày, và có thể xoá tin cũ.

## Cấu trúc

```
News/
├── app.py            # Web app (Flask)
├── fetch_news.py     # Script lấy tin từ RSS
├── summarizer.py     # Tóm tắt tiếng Việt + tiếng Nhật bằng Gemini API
├── tts.py            # Đọc tin bằng Google Cloud Text-to-Speech (có cache)
├── database.py       # SQLite helpers
├── .env              # GEMINI_API_KEY, cấu hình TTS (tự tạo từ .env.example)
├── run_daily.sh      # Script cho cron chạy hàng ngày
├── requirements.txt
├── templates/index.html
├── static/style.css
└── data/
    ├── news.db       # Database (tự tạo)
    ├── fetch.log     # Log khi chạy qua cron
    ├── newsai.json   # Key service account Google Cloud (tự thêm, KHÔNG commit)
    └── tts/          # Cache file MP3 đã tạo (tự tạo)
```

## Nguồn tin

- **Tiếng Anh:** TechCrunch, The Verge, Ars Technica, Hacker News
- **Tiếng Nhật:** GIGAZINE, ITmedia NEWS, PC Watch (Impress)

Muốn thêm/bớt nguồn: sửa danh sách `FEEDS` trong `fetch_news.py`.

## Tóm tắt song ngữ Việt - Nhật (Gemini API)

Sau khi lấy tin, `summarizer.py` gửi các bài theo lô 10 bài lên Gemini (mặc định `gemini-3.5-flash-lite`, structured outputs) để dịch tiêu đề và viết tóm tắt 2-3 câu bằng **tiếng Việt** (`title_vi` / `summary_vi`) và **tiếng Nhật** (`title_ja` / `summary_ja`).

- Cần `GEMINI_API_KEY`: sao chép `.env.example` thành `.env` rồi điền key (lấy tại https://aistudio.google.com/apikey).
- Nếu thiếu key, bước tóm tắt **tự bỏ qua** (web hiển thị bản gốc); lần chạy sau có key sẽ tóm tắt bù các bài còn thiếu.
- Mỗi lần chạy xử lý tối đa **40 bài mới nhất** chưa đủ hai ngôn ngữ (`MAX_PER_RUN` trong `summarizer.py`). Bài cũ được bù dần qua các lần chạy; bài đã có bản Việt thì **giữ nguyên**, chỉ bổ sung bản Nhật.
- Khi Gemini báo lỗi tạm thời (429/500/503), script thử lại model hiện tại sau 5s, 20s; nếu vẫn lỗi thì **tự chuyển sang model dự phòng** (mặc định `gemini-3.5-flash`) và dùng nó cho phần còn lại của lần chạy. Đổi model bằng `GEMINI_MODEL` và `GEMINI_FALLBACK_MODELS` (cách nhau bằng dấu phẩy) trong `.env`, không cần sửa code. Model dự phòng thường đắt hơn bản `flash-lite`.
- Chạy riêng bước tóm tắt: `./venv/bin/python summarizer.py`

## Đọc tin bằng giọng nói (Google Cloud TTS)

Mỗi bài có nút **🔊 Đọc tiếng Việt** và **🔊 日本語で読む**; đầu mỗi ngày có **Đọc tất cả (Việt)** và **全部読む (日本語)** (chỉ đọc các bài đang hiển thị theo bộ lọc nguồn). Bấm lại để dừng.

Cách hoạt động: server gọi Google Cloud TTS (mặc định model `gemini-3.1-flash-tts-preview`, giọng `Achernar`), lưu MP3 vào `data/tts/`. **Mỗi bài/ngôn ngữ chỉ gọi Google một lần**, những lần nghe sau phát ngay từ cache. Nếu Google lỗi, trang tự dùng giọng có sẵn của trình duyệt.

- **Chỉ bấm nghe mới tốn chi phí**: mở trang, lọc, xoá hay chạy cron không gọi TTS. Lần nghe đầu của mỗi bài mất khoảng 10-15 giây để Google tạo âm thanh (khi "Đọc tất cả", bài kế tiếp được tải trước).
- Gemini TTS tính phí theo token, **không** nằm trong hạn mức miễn phí ký tự của Cloud TTS thường. Nên đặt cảnh báo ngân sách trong Google Cloud Billing.

### Thiết lập

1. Trong Google Cloud console, chọn project và bật **Cloud Text-to-Speech API** và **Vertex AI API** (hiện tên "Agent Platform API").
2. Tạo **service account**, cấp role **Vertex AI User**, rồi tạo key JSON.
3. Lưu file key thành `data/newsai.json` (hoặc đặt đường dẫn khác bằng `GOOGLE_TTS_CREDENTIALS` trong `.env`). File này chứa private key: đã nằm trong `.gitignore`, **không commit, không chia sẻ**.

Có thể đổi giọng/model/prompt bằng `TTS_VOICE`, `TTS_MODEL`, `TTS_PROMPT` trong `.env` (xem `.env.example`).

> Nếu mở web app ra internet công khai, ai cũng bấm đọc được và làm tốn chi phí TTS của bạn. Chỉ nên chạy ở máy cá nhân, hoặc thêm xác thực/giới hạn số lần gọi trước khi công khai.

## Xoá tin cũ

- **🗑 Xoá** ở cuối mỗi bài: xoá bài đó.
- **🗑 Xoá cả ngày** ở đầu trang ngày: xoá toàn bộ bài của ngày đang xem.

Cả hai đều hỏi xác nhận, và xoá luôn file âm thanh đã cache của các bài đó. Việc xoá **không hoàn tác được**; lần chạy `fetch_news.py` sau có thể lấy lại bài cũ nếu nó vẫn còn trong RSS.

## Cài đặt

```bash
cd /Users/kaka/Program/News
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env   # rồi điền GEMINI_API_KEY
```

## Sử dụng

**1. Lấy tin (lần đầu hoặc bất cứ lúc nào):**

```bash
./venv/bin/python fetch_news.py
```

**2. Chạy web:**

```bash
./venv/bin/python app.py
```

Mở http://127.0.0.1:5001 — trang chủ hiển thị tin ngày mới nhất, sidebar bên trái (hoặc ô chọn ngày trên điện thoại) cho phép xem lại tin các ngày trước, có nút lọc theo nguồn.

> Lưu ý macOS: dùng cổng 5001 vì cổng 5000 bị AirPlay Receiver chiếm sẵn (System Settings > General > AirDrop & Handoff), truy cập 127.0.0.1:5000 sẽ ra trang lỗi 403 của AirPlay chứ không phải app.

## Tự động cập nhật hàng ngày (cron)

Mở crontab:

```bash
crontab -e
```

Thêm dòng sau để chạy lúc **7:00 sáng mỗi ngày**:

```
0 7 * * * /Users/kaka/Program/News/run_daily.sh
```

Log mỗi lần chạy được ghi vào `data/fetch.log`.

> Lưu ý macOS: lần đầu cron chạy, hệ thống có thể hỏi quyền truy cập thư mục — chấp nhận là được. Máy phải đang bật tại thời điểm cron chạy; nếu máy ngủ, có thể đổi sang `launchd` (StartCalendarInterval) để chạy bù khi máy thức dậy.

## Ghi chú

- Bài viết được khử trùng lặp theo `link` — chạy script nhiều lần trong ngày không tạo bài trùng.
- Tin được nhóm theo **ngày lấy tin** (`fetched_date`), nên lịch sử xem lại chính là các ngày script đã chạy.
- Khi cập nhật code trên server: chỉ sửa `summarizer.py`/`fetch_news.py` thì không cần restart web app; sửa `app.py`, `tts.py` hay template thì cần restart.
