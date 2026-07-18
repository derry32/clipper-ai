import yt_dlp
import contextlib
import io
import subprocess
from pathlib import Path


class _SilentLogger:
    """Route all yt-dlp output away from stdout/stderr.

    When the backend runs as an Electron child process on Windows, its stderr
    handle can be invalid, so yt-dlp crashes with ``OSError: [Errno 22]`` the
    moment it tries to flush a warning. Giving yt-dlp a logger makes it send
    messages here instead of ever touching the broken stream.
    """

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


class DownloadCancelledError(Exception):
    pass

def quality_to_format(quality: str) -> str:
    """yt-dlp format selector for a requested quality label.

    Heights use '<=' so yt-dlp gracefully falls back to the best resolution at
    or below the target when the exact one isn't available.
    """
    caps = {"2160p": 2160, "1440p": 1440, "1080p": 1080, "720p": 720, "480p": 480}
    h = caps.get(quality)
    if h:
        return f"bestvideo[height<={h}][ext=mp4]+bestaudio[ext=m4a]/best[height<={h}][ext=mp4]/best"
    return 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best'


def probe_formats(url: str) -> list:
    """Available video heights for a URL, descending & unique, via yt-dlp."""
    import json
    cmd = [
        "yt-dlp",
        "--dump-json",
        "--no-warnings",
        "--extractor-args", "youtube:player_client=android,web",
        url
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return []
    try:
        info = json.loads(res.stdout)
    except Exception:
        return []
    formats = info.get("formats", [])
    heights = {f.get("height") for f in formats if isinstance(f, dict) and f.get("height")}
    return sorted(list(heights), reverse=True)


def download_youtube_video(url: str, output_path: str, quality: str = "best", is_cancelled: callable = None) -> Path:
    format_str = quality_to_format(quality)

    cmd = [
        "yt-dlp",
        "-f", format_str,
        "-o", output_path,
        "--merge-output-format", "mp4",
        "--quiet",
        "--no-warnings",
        "--extractor-args", "youtube:player_client=android,web",
        url
    ]
    
    if is_cancelled:
        import time, threading
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        def check_cancel():
            while process.poll() is None:
                if is_cancelled():
                    process.kill()
                    break
                time.sleep(1)
                
        t = threading.Thread(target=check_cancel, daemon=True)
        t.start()
        
        stdout, stderr = process.communicate()
        
        if is_cancelled():
            raise DownloadCancelledError("Download cancelled by user")
        if process.returncode != 0:
            err = stderr.decode("utf-8", "ignore")
            raise Exception(f"yt-dlp error: {err}")
    else:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", "ignore")
            raise Exception(f"yt-dlp error: {err}")

    return Path(output_path)



def extract_audio(video_path: str, audio_path: str) -> str:
    """Extract a compact mono 16kHz audio track for speech-to-text.

    Whisper only accepts audio and caps uploads at 25MB, so sending the raw
    (often multi-GB) video fails on real long-form content. A mono 16kHz MP3
    stays tiny even for hour-long videos while keeping speech intelligible.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-b:a", "64k",
        audio_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return audio_path
