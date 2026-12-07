import os, time
from dotenv import load_dotenv
load_dotenv(".env")
from google import genai
from google.genai import errors
key = os.environ.get("GEMINI_API_KEY", "")
print("key có:", bool(key), "độ dài:", len(key))        # không in nội dung key
c = genai.Client(api_key=key)
for m in ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.1-flash-lite"]:
    t = time.time()
    try:
        r = c.models.generate_content(model=m, contents="Trả lời một chữ: xin chào")
        print(m, "OK", round(time.time()-t, 1), "s")
    except errors.APIError as e:
        print(m, "HTTP", e.code, e.status, e.message[:120])