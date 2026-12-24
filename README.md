# Batch Video Downloader

A lightweight local web UI for `yt-dlp` to paste multiple video/reel links at once and download them concurrently.

## Requirements
- Python 3.10+ (uses only the Python standard library)
- `yt-dlp`
- `ffmpeg` (recommended for merging 1080p/4K video+audio and MP3 extraction)

## Usage
```powershell
python server.py
```
Then open **http://127.0.0.1:8765** in your browser.
