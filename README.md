# Batch Video Downloader

A zero-dependency local web UI for `yt-dlp` to paste multiple video/reel links (YouTube, Instagram, etc.) at once and download them concurrently—from your PC or your phone on the same Wi-Fi.

## Features
- **Batch Paste:** Paste multiple links at once; each pasted link automatically moves to a new line.
- **Concurrent Queue:** Downloads 2 videos at a time with live progress %, size, speed, ETA, and cancel support.
- **Quality Presets:** Best Video + Audio (MP4), 4K (2160p), 1440p, 1080p, 720p, 480p, 360p, or Audio Only (MP3).
- **One-Click `yt-dlp` Setup:** If `yt-dlp` isn't on your `PATH`, click **Auto-Download** in the UI to fetch the official release into `bin/`.
- **Browser Cookies:** Optional `--cookies-from-browser` support (Chrome, Edge, Firefox) for Instagram Reels or login-walled videos.
- **Mobile Access (Same Wi-Fi):** Displays your LAN URL in the header and adds a **Save** button on completed downloads so you can pull videos directly onto your phone.
- **Silent Windows Auto-Start:** Optional `setup_autostart.bat` + `start_silent.vbs` to run in the background on Windows login with no console window.

## Requirements
- **Python 3.10+** (uses only the Python standard library—no `pip install` needed)
- **`yt-dlp`** (auto-downloaded via the UI, or installed on `PATH`)
- **`ffmpeg`** (required for merging high-resolution video + audio and MP3 extraction)

## Quick Start (PC)
```powershell
python server.py
```
Open **http://127.0.0.1:8765** in your browser. Downloads are saved to `~/Downloads/BatchVideos` by default.

## Windows Auto-Start & Mobile Wi-Fi Setup
1. Double-click `setup_autostart.bat` once to:
   - Add `start_silent.vbs` to Windows Startup (runs `server.py` silently on login).
   - Allow TCP port `8765` through Windows Firewall for private Wi-Fi networks.
2. On your phone (same Wi-Fi), open the **Mobile (Wi-Fi)** URL shown in the app header (e.g. `http://192.168.x.x:8765`).
3. Tap **Save** on any completed download to save a copy to your phone. *(Tip: Use **Add to Home Screen** in your mobile browser to pin it like an app.)*

> **Looking for a standalone Android app (no PC required)?** Check out [Seal](https://github.com/JunkFood02/Seal) (also on F-Droid) or [YTDLnis](https://github.com/deniscerri/ytdlnis), which bundle `yt-dlp` + `ffmpeg` directly on Android.
