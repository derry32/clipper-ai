import yt_dlp
url = "https://www.youtube.com/watch?v=ThxxRd0vSnY"
ydl_opts = {
    'quiet': False,
    'extractor_args': {'youtube': {'player_client': ['android', 'web']}}
}
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(url, download=False)
    print("SUCCESS", len(info.get('formats', [])))
