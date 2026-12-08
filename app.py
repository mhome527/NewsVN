#!/usr/bin/env python3
"""Web app hiển thị tin công nghệ hàng ngày.

Chạy:  python3 app.py  rồi mở http://127.0.0.1:5001
"""
import os
from datetime import date, datetime, timedelta

from dotenv import load_dotenv
from flask import (Flask, abort, jsonify, redirect, render_template, request,
                   send_file)

import database
import tts

load_dotenv()

app = Flask(__name__)

# Các mốc "xoá bài cũ hơn N ngày" cho phép chọn
OLDER_OPTIONS = (30, 60, 90)


def _cutoff(days):
    """Ngày mốc: bài có fetched_date < mốc này là cũ hơn `days` ngày."""
    return (date.today() - timedelta(days=days)).isoformat()
database.init_db()


@app.template_filter("vn_date")
def vn_date(date_str):
    """2026-06-12 -> 12/06/2026"""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        return date_str


@app.route("/")
def index():
    """Trang chủ: tin của ngày mới nhất có dữ liệu."""
    day = database.latest_date()
    if not day:
        return render_template("index.html", articles=[], day=None,
                               dates=[], is_today=False)
    return show_date(day)


@app.route("/date/<day>")
def show_date(day):
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        abort(404)
    articles = database.articles_by_date(day)
    dates = database.all_dates()
    sources = sorted({a["source"] for a in articles})
    older_counts = {d: database.count_older_than(_cutoff(d)) for d in OLDER_OPTIONS}
    return render_template(
        "index.html",
        articles=articles,
        day=day,
        dates=dates,
        sources=sources,
        is_today=(day == date.today().isoformat()),
        months=database.all_months(),
        older_options=OLDER_OPTIONS,
        older_counts=older_counts,
    )


@app.route("/delete/article/<int:article_id>", methods=["POST"])
def delete_article(article_id):
    """Xoá một bài, rồi quay lại trang ngày đang xem."""
    database.delete_article(article_id)
    tts.delete_cached(article_id)
    return redirect(_safe_back())


@app.route("/delete/date/<day>", methods=["POST"])
def delete_day(day):
    """Xoá toàn bộ bài của một ngày."""
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        abort(404)
    for aid in database.article_ids_by_date(day):
        tts.delete_cached(aid)
    database.delete_day(day)
    return redirect("/")


@app.route("/delete/month/<month>", methods=["POST"])
def delete_month(month):
    """Xoá toàn bộ bài của một tháng (YYYY-MM)."""
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        abort(404)
    for aid in database.article_ids_by_month(month):
        tts.delete_cached(aid)
    database.delete_month(month)
    return redirect("/")


@app.route("/delete/older", methods=["POST"])
def delete_older():
    """Xoá các bài cũ hơn N ngày (N chỉ nhận các giá trị trong OLDER_OPTIONS)."""
    try:
        days = int(request.form.get("days", ""))
    except ValueError:
        abort(400)
    if days not in OLDER_OPTIONS:
        abort(400)
    cutoff = _cutoff(days)
    for aid in database.article_ids_older_than(cutoff):
        tts.delete_cached(aid)
    database.delete_older_than(cutoff)
    return redirect("/")


@app.route("/tts/<int:article_id>/<lang>.mp3")
def tts_audio(article_id, lang):
    """Âm thanh đọc bài theo ngôn ngữ vi/ja (Google Cloud TTS, có cache)."""
    if lang not in tts.LANGS:
        abort(404)
    article = database.get_article(article_id)
    if not article:
        abort(404)
    try:
        return send_file(tts.get_audio(article, lang), mimetype="audio/mpeg")
    except tts.TTSError as e:
        app.logger.error("TTS lỗi: %s", e)
        return jsonify(error=str(e)), 502


def _safe_back():
    """Chỉ cho phép redirect về đường dẫn nội bộ."""
    nxt = request.form.get("next", "/")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else "/"


if __name__ == "__main__":
    # Local (mặc định): chỉ nghe ở 127.0.0.1, bật debug.
    # Server: đặt HOST=0.0.0.0 trong .env để truy cập được từ bên ngoài.
    # Cổng 5000 bị AirPlay Receiver của macOS chiếm sẵn -> mặc định dùng 5001.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5001"))
    # Debug mặc định chỉ bật khi chạy local. Khi mở ra ngoài (HOST khác loopback)
    # debug tắt, vì debugger của Werkzeug cho phép chạy code từ xa; muốn bật thì
    # đặt FLASK_DEBUG=1 một cách có chủ ý.
    local_only = host in ("127.0.0.1", "localhost", "::1")
    debug = os.environ.get("FLASK_DEBUG", "1" if local_only else "0").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)
