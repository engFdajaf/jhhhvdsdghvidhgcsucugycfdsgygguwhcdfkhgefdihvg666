#!/usr/bin/env python3
"""Run a Cloudflare Quick Tunnel and publish its URL for the dashboard widget."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIN_DIR = ROOT / ".bin"
BIN_PATH = BIN_DIR / "cloudflared"
STATUS_PATH = Path(os.environ.get("TUNNEL_STATUS_FILE", ROOT / "tunnel_status.json"))
TARGET = os.environ.get("TUNNEL_TARGET", "http://127.0.0.1:20048").strip()
URL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


def publish(status, url="", message=""):
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = STATUS_PATH.with_suffix(STATUS_PATH.suffix + ".tmp")
    temp.write_text(json.dumps({"status": status, "url": url, "message": message,
                                "updated_at": int(time.time())}, ensure_ascii=False),
                    encoding="utf-8")
    temp.replace(STATUS_PATH)


def install_binary():
    if BIN_PATH.is_file() and os.access(BIN_PATH, os.X_OK):
        return
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        asset = "cloudflared-linux-amd64"
    elif machine in ("aarch64", "arm64"):
        asset = "cloudflared-linux-arm64"
    else:
        raise RuntimeError("معمارية الخادم غير مدعومة: " + machine)
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    url = "https://github.com/cloudflare/cloudflared/releases/latest/download/" + asset
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    temp = BIN_PATH.with_suffix(".download")
    with urllib.request.urlopen(request, timeout=90) as response, temp.open("wb") as output:
        shutil.copyfileobj(response, output)
    if temp.stat().st_size < 1_000_000:
        temp.unlink(missing_ok=True)
        raise RuntimeError("ملف cloudflared الذي تم تنزيله غير مكتمل")
    temp.replace(BIN_PATH)
    BIN_PATH.chmod(0o755)


def main():
    publish("installing", message="جاري تجهيز Cloudflare Tunnel...")
    install_binary()
    publish("starting", message="تم تثبيت cloudflared؛ جاري إنشاء الرابط...")
    command = [str(BIN_PATH), "tunnel", "--url", TARGET]
    print("تشغيل: cloudflared tunnel --url " + TARGET, flush=True)
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, bufsize=1)
    try:
        assert process.stdout is not None
        for line in process.stdout:
            line = line.rstrip()
            if line:
                print("[cloudflared] " + line, flush=True)
            match = URL_RE.search(line)
            if match:
                public_url = match.group(0)
                publish("online", url=public_url, message="الرابط جاهز")
                print("CLOUDFLARE_URL=" + public_url, flush=True)
        code = process.wait()
        publish("error", message=f"توقف cloudflared برمز خروج {code}")
        raise SystemExit(code or 1)
    except BaseException:
        if process.poll() is None:
            process.terminate()
        raise
    finally:
        if process.poll() is None:
            process.kill()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        publish("error", message=f"تعذر تشغيل Cloudflare Tunnel: {type(exc).__name__}: {exc}")
        print("[cloudflared] ERROR: " + str(exc), file=sys.stderr, flush=True)
        raise
