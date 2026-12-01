"""獨立 DEV nginx 與既有憑證輪替監看；不操作其他 nginx。"""
import hashlib
from pathlib import Path
import signal
import subprocess
import time


def certificate_version():
    cert = Path('/run/dev-ingress-tls/cert.pem')
    key = Path('/run/dev-ingress-tls/key.pem')
    return hashlib.sha256(cert.read_bytes()).hexdigest(), key.stat().st_mtime_ns


subprocess.run(['nginx', '-t'], check=True)
process = subprocess.Popen(['nginx', '-g', 'daemon off;'])
signal.signal(signal.SIGTERM, lambda *_: process.terminate())
signal.signal(signal.SIGINT, lambda *_: process.terminate())
previous = certificate_version()
while process.poll() is None:
    time.sleep(5)
    try:
        current = certificate_version()
        if current != previous:
            checked = subprocess.run(['nginx', '-t'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if checked.returncode == 0:
                subprocess.run(['nginx', '-s', 'reload'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                previous = current
                print('獨立 DEV TLS 憑證已重新載入。', flush=True)
    except (OSError, subprocess.CalledProcessError):
        print('DEV 憑證更新尚未完整，維持現有憑證並等待重試。', flush=True)
raise SystemExit(process.returncode)
