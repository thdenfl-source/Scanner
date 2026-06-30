"""
YouTube 다운로더 — Flask 백엔드

브라우저만으로는 YouTube 다운로드가 불가능하므로(CORS / YouTube 보호 정책),
이 백엔드가 yt-dlp 를 사용해 실제 다운로드를 수행하고 그 파일을 사용자에게 전달한다.

엔드포인트
  GET  /              메인 페이지(static/index.html)
  POST /api/info      { url } -> 영상 메타데이터(제목, 썸네일, 길이 등)
  POST /api/download  { url, quality } -> 파일 스트리밍 다운로드

quality 값
  max     : 최대 화질 (bestvideo+bestaudio, mp4)
  medium  : 중간 화질 (<=720p, mp4)
  min     : 최소 화질 (가장 낮은 화질, mp4)
  mp3     : 오디오만 추출 (mp3 192kbps) — ffmpeg 필요
"""

import os
import re
import shutil
import tempfile
import threading
import time

from flask import (
    Flask,
    jsonify,
    request,
    send_file,
    send_from_directory,
)
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

app = Flask(__name__, static_folder="static", static_url_path="")

# quality 키 -> yt-dlp format 선택자
FORMAT_SELECTORS = {
    "max": "bestvideo*+bestaudio/best",
    "medium": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "min": "worstvideo+worstaudio/worst",
}

# 사용자에게 보여줄 라벨(파일명/UI용)
QUALITY_LABELS = {
    "max": "최대용량",
    "medium": "중간용량",
    "min": "최소용량",
    "mp3": "MP3",
}

# 동시에 너무 많은 임시 디렉터리가 남지 않도록, 다운로드 후 정리한다.
_YOUTUBE_URL_RE = re.compile(
    r"^(https?://)?(www\.)?(m\.)?(youtube\.com|youtu\.be|music\.youtube\.com)/",
    re.IGNORECASE,
)


def _is_valid_youtube_url(url: str) -> bool:
    return bool(url) and bool(_YOUTUBE_URL_RE.match(url.strip()))


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/info", methods=["POST"])
def api_info():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()

    if not _is_valid_youtube_url(url):
        return jsonify({"error": "올바른 YouTube 링크를 입력해 주세요."}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadError as exc:
        return jsonify({"error": f"영상 정보를 가져오지 못했습니다: {exc}"}), 502
    except Exception as exc:  # noqa: BLE001 - 사용자에게 메시지 전달
        return jsonify({"error": f"오류가 발생했습니다: {exc}"}), 500

    duration = info.get("duration") or 0
    return jsonify(
        {
            "id": info.get("id"),
            "title": info.get("title"),
            "uploader": info.get("uploader"),
            "thumbnail": info.get("thumbnail"),
            "duration": duration,
            "duration_text": _format_duration(duration),
        }
    )


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    quality = (data.get("quality") or "max").strip()

    if not _is_valid_youtube_url(url):
        return jsonify({"error": "올바른 YouTube 링크를 입력해 주세요."}), 400
    if quality not in QUALITY_LABELS:
        return jsonify({"error": "지원하지 않는 화질 옵션입니다."}), 400

    tmp_dir = tempfile.mkdtemp(prefix="ytdl_")

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "outtmpl": os.path.join(tmp_dir, "%(title)s.%(ext)s"),
        # 파일명에 들어가면 안 되는 문자를 제한해 OS 호환성을 높인다.
        "restrictfilenames": False,
        "windowsfilenames": True,
    }

    if quality == "mp3":
        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
    else:
        ydl_opts["format"] = FORMAT_SELECTORS[quality]
        # 화질 옵션은 mp4 컨테이너로 병합한다(ffmpeg 사용).
        ydl_opts["merge_output_format"] = "mp4"

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filepath = ydl.prepare_filename(info)

            # 후처리(mp3 변환/mp4 병합) 후 확장자가 바뀔 수 있으므로 보정한다.
            if quality == "mp3":
                filepath = os.path.splitext(filepath)[0] + ".mp3"
            elif not os.path.exists(filepath):
                base = os.path.splitext(filepath)[0]
                if os.path.exists(base + ".mp4"):
                    filepath = base + ".mp4"

        if not os.path.exists(filepath):
            # 마지막 보루: 임시 디렉터리에서 생성된 파일을 찾는다.
            produced = [
                os.path.join(tmp_dir, f) for f in os.listdir(tmp_dir)
            ]
            produced = [p for p in produced if os.path.isfile(p)]
            if not produced:
                raise FileNotFoundError("다운로드된 파일을 찾을 수 없습니다.")
            filepath = max(produced, key=os.path.getsize)

        download_name = os.path.basename(filepath)
    except DownloadError as exc:
        _cleanup_dir(tmp_dir)
        return jsonify({"error": f"다운로드에 실패했습니다: {exc}"}), 502
    except Exception as exc:  # noqa: BLE001
        _cleanup_dir(tmp_dir)
        return jsonify({"error": f"오류가 발생했습니다: {exc}"}), 500

    # 파일을 전송한 뒤 임시 디렉터리를 정리한다.
    _schedule_cleanup(tmp_dir, delay=300)

    return send_file(
        filepath,
        as_attachment=True,
        download_name=download_name,
    )


def _format_duration(seconds: int) -> str:
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _cleanup_dir(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)


def _schedule_cleanup(path: str, delay: int = 300) -> None:
    """파일 전송이 끝날 시간을 준 뒤 임시 디렉터리를 비동기로 삭제한다."""

    def _worker():
        time.sleep(delay)
        _cleanup_dir(path)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
