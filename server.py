import json
import os
import re
import shutil
import socket
import subprocess
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

APP_DIR = Path(__file__).resolve().parent
BIN_DIR = APP_DIR / "bin"
LOCAL_YTDLP_BIN = BIN_DIR / ("yt-dlp.exe" if os.name == "nt" else "yt-dlp")
DEFAULT_OUTPUT_DIR = Path.home() / "Downloads" / "BatchVideos"
MAX_CONCURRENT_DOWNLOADS = 2
SUBPROCESS_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

PROGRESS_RE = re.compile(
    r"\[download\]\s+(\d+(?:\.\d+)?)%(?:\s+of\s+~?\s*([^\s]+))?(?:\s+at\s+([^\s]+))?(?:\s+ETA\s+([^\s]+))?"
)
DEST_RE = re.compile(r"\[download\]\s+Destination:\s+(.+)")
MERGER_RE = re.compile(r"\[Merger\]\s+Merging formats into \"(.+)\"")
ALREADY_RE = re.compile(r"\[download\]\s+(.+)\s+has already been downloaded")

JOBS_LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
JOB_ORDER: list[str] = []
CANCEL_FLAGS: dict[str, threading.Event] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOWNLOADS)


def get_lan_ip() -> str:
    """Best-effort local network IPv4 address for mobile access."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def resolve_ytdlp(custom_path: str = "") -> list[str] | None:
    """Return command prefix to invoke yt-dlp, or None if not found."""
    custom = custom_path.strip().strip('"')
    if custom:
        p = Path(custom)
        if p.is_file():
            return [str(p)]
        found = shutil.which(custom)
        if found:
            return [found]

    if LOCAL_YTDLP_BIN.is_file():
        return [str(LOCAL_YTDLP_BIN)]

    found = shutil.which("yt-dlp")
    if found:
        return [found]

    # Check if installed as a Python module in the current interpreter
    try:
        res = subprocess.run(
            ["python", "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=SUBPROCESS_FLAGS,
        )
        if res.returncode == 0:
            return ["python", "-m", "yt_dlp"]
    except Exception:
        pass
    return None


def build_ytdlp_args(
    cmd_prefix: list[str],
    url: str,
    quality: str,
    cookies_browser: str,
    output_dir: Path,
) -> list[str]:
    output_template = str(output_dir / "%(title).120B [%(id)s].%(ext)s")
    args = [
        *cmd_prefix,
        "--newline",
        "--no-playlist",
        "--restrict-filenames",
        "-o",
        output_template,
    ]

    height_caps = {
        "2160p": 2160,
        "1440p": 1440,
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
        "360p": 360,
    }

    if quality in height_caps:
        h = height_caps[quality]
        args += [
            "-f",
            f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best",
            "--merge-output-format",
            "mp4",
        ]
    elif quality == "audio":
        args += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:  # best
        args += [
            "-f",
            "bestvideo+bestaudio/best",
            "--merge-output-format",
            "mp4",
        ]

    if cookies_browser and cookies_browser != "none":
        args += ["--cookies-from-browser", cookies_browser]

    args.append(url)
    return args


def update_job(job_id: str, **fields) -> None:
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(fields)


def run_download_job(job_id: str, cmd_prefix: list[str], quality: str, cookies_browser: str, output_dir: Path) -> None:
    cancel_event = CANCEL_FLAGS[job_id]
    if cancel_event.is_set():
        update_job(job_id, status="cancelled")
        return

    with JOBS_LOCK:
        url = JOBS[job_id]["url"]

    output_dir.mkdir(parents=True, exist_ok=True)
    args = build_ytdlp_args(cmd_prefix, url, quality, cookies_browser, output_dir)
    update_job(job_id, status="downloading", progress=0.0, error="")

    proc = None
    last_lines: list[str] = []
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=SUBPROCESS_FLAGS,
        )

        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if cancel_event.is_set():
                proc.terminate()
                update_job(job_id, status="cancelled")
                return

            line = raw_line.strip()
            if not line:
                continue
            last_lines.append(line)
            if len(last_lines) > 15:
                last_lines.pop(0)

            m_prog = PROGRESS_RE.search(line)
            if m_prog:
                pct = float(m_prog.group(1))
                size = m_prog.group(2) or ""
                speed = m_prog.group(3) or ""
                eta = m_prog.group(4) or ""
                update_job(
                    job_id,
                    progress=pct,
                    size=size,
                    speed=speed,
                    eta=eta,
                )
                continue

            m_dest = DEST_RE.search(line)
            if m_dest:
                p = Path(m_dest.group(1))
                update_job(job_id, filename=p.name, filepath=str(p))
                continue

            m_merge = MERGER_RE.search(line)
            if m_merge:
                p = Path(m_merge.group(1))
                update_job(job_id, filename=p.name, filepath=str(p))
                continue

            m_already = ALREADY_RE.search(line)
            if m_already:
                p = Path(m_already.group(1))
                update_job(job_id, filename=p.name, filepath=str(p), progress=100.0)

        code = proc.wait()
        if cancel_event.is_set():
            update_job(job_id, status="cancelled")
        elif code == 0:
            update_job(job_id, status="done", progress=100.0, eta="00:00")
        else:
            err_msg = last_lines[-1] if last_lines else f"yt-dlp exited with code {code}"
            update_job(job_id, status="error", error=err_msg)
    except Exception as exc:
        if proc and proc.poll() is None:
            proc.terminate()
        update_job(job_id, status="error", error=str(exc))


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return  # Keep terminal output clean

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            html_path = APP_DIR / "index.html"
            content = html_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if parsed.path == "/api/health":
            ytdlp_cmd = resolve_ytdlp()
            ffmpeg_path = shutil.which("ffmpeg")
            port = int(os.environ.get("PORT", "8765"))
            lan_ip = get_lan_ip()
            self._send_json(
                {
                    "ytdlp_found": ytdlp_cmd is not None,
                    "ytdlp_cmd": " ".join(ytdlp_cmd) if ytdlp_cmd else "",
                    "ffmpeg_found": ffmpeg_path is not None,
                    "default_output_dir": str(DEFAULT_OUTPUT_DIR),
                    "lan_url": f"http://{lan_ip}:{port}",
                }
            )
            return

        if parsed.path.startswith("/api/file/"):
            jid = parsed.path.removeprefix("/api/file/").strip()
            with JOBS_LOCK:
                job = JOBS.get(jid)
                fpath = Path(job["filepath"]) if job and job.get("filepath") else None
            if not fpath or not fpath.is_file():
                self._send_json({"error": "File not found"}, HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{fpath.name}"')
            self.send_header("Content-Length", str(fpath.stat().st_size))
            self.end_headers()
            with open(fpath, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return

        if parsed.path == "/api/jobs":
            with JOBS_LOCK:
                jobs_list = [JOBS[jid] for jid in JOB_ORDER if jid in JOBS]
            self._send_json({"jobs": jobs_list})
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            data = self._read_json()
        except Exception:
            self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
            return

        if parsed.path == "/api/download":
            raw_urls = data.get("urls", [])
            quality = data.get("quality", "best")
            cookies_browser = data.get("cookies_browser", "none")
            output_dir_str = (data.get("output_dir") or "").strip()
            custom_ytdlp = (data.get("ytdlp_path") or "").strip()

            cmd_prefix = resolve_ytdlp(custom_ytdlp)
            if not cmd_prefix:
                self._send_json(
                    {
                        "error": "yt-dlp was not found on PATH. Enter the full path to yt-dlp.exe in Settings."
                    },
                    HTTPStatus.BAD_REQUEST,
                )
                return

            output_dir = Path(output_dir_str).expanduser() if output_dir_str else DEFAULT_OUTPUT_DIR

            valid_urls: list[str] = []
            seen: set[str] = set()
            for raw_item in raw_urls:
                for u in re.split(r"(?=https?://)", str(raw_item).strip(), flags=re.IGNORECASE):
                    u = u.strip()
                    if not u or u in seen:
                        continue
                    p = urlparse(u)
                    if p.scheme in ("http", "https") and p.netloc:
                        seen.add(u)
                        valid_urls.append(u)

            if not valid_urls:
                self._send_json({"error": "No valid http/https URLs provided."}, HTTPStatus.BAD_REQUEST)
                return

            created_ids: list[str] = []
            with JOBS_LOCK:
                for url in valid_urls:
                    jid = uuid.uuid4().hex[:10]
                    JOBS[jid] = {
                        "id": jid,
                        "url": url,
                        "status": "queued",
                        "progress": 0.0,
                        "size": "",
                        "speed": "",
                        "eta": "",
                        "filename": "",
                        "filepath": "",
                        "error": "",
                    }
                    JOB_ORDER.insert(0, jid)
                    CANCEL_FLAGS[jid] = threading.Event()
                    created_ids.append(jid)

            for jid in created_ids:
                EXECUTOR.submit(run_download_job, jid, cmd_prefix, quality, cookies_browser, output_dir)

            self._send_json({"queued": len(created_ids), "output_dir": str(output_dir)})
            return

        if parsed.path == "/api/cancel":
            jid = data.get("id", "")
            if jid in CANCEL_FLAGS:
                CANCEL_FLAGS[jid].set()
                update_job(jid, status="cancelled")
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/clear":
            with JOBS_LOCK:
                to_keep = [
                    jid
                    for jid in JOB_ORDER
                    if jid in JOBS and JOBS[jid]["status"] in ("queued", "downloading")
                ]
                for jid in list(JOBS.keys()):
                    if jid not in to_keep:
                        JOBS.pop(jid, None)
                        CANCEL_FLAGS.pop(jid, None)
                JOB_ORDER[:] = to_keep
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/install-ytdlp":
            BIN_DIR.mkdir(parents=True, exist_ok=True)
            url = (
                "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
                if os.name == "nt"
                else "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"
            )
            tmp_path = LOCAL_YTDLP_BIN.with_suffix(".tmp")
            try:
                req = Request(url, headers={"User-Agent": "batch-video-downloader"})
                with urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
                    shutil.copyfileobj(resp, out)
                if os.name != "nt":
                    os.chmod(tmp_path, 0o755)
                tmp_path.replace(LOCAL_YTDLP_BIN)
                self._send_json({"ok": True, "path": str(LOCAL_YTDLP_BIN)})
            except Exception as exc:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                self._send_json({"error": f"Failed to download yt-dlp: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if parsed.path == "/api/open-folder":
            output_dir_str = (data.get("output_dir") or "").strip()
            output_dir = Path(output_dir_str).expanduser() if output_dir_str else DEFAULT_OUTPUT_DIR
            output_dir.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(output_dir))
            self._send_json({"ok": True})
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def main() -> None:
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("0.0.0.0", port), RequestHandler)
    lan_ip = get_lan_ip()
    print(f"Batch Video Downloader running at http://127.0.0.1:{port} (LAN: http://{lan_ip}:{port})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
