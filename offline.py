"""Local browser interface for the scanner, using only the Python standard library."""

import argparse
import json
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from leakage import scan_file


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "contoh_leakage.py"
MAX_BYTES = 5 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send_content(self, status, content, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        ))
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, data):
        self.send_content(status, json.dumps(data).encode(), "application/json; charset=utf-8")

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if self.headers.get("Host") == host and origin in (None, f"http://{host}"):
            return True
        self.send_json(HTTPStatus.FORBIDDEN, {"error": "Buka aplikasi dari alamat lokal di peluncur."})
        return False

    def send_scan(self, name, content):
        try:
            scan = scan_file(name, content)
        except (ValueError, RecursionError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": f"File gagal dibaca. {error}"})
            return
        self.send_json(HTTPStatus.OK, {
            "name": name,
            "checked": scan.checked,
            "skipped": scan.skipped,
            "findings": [
                {
                    "rule": finding.rule,
                    "location": str(finding.location),
                    "evidence": finding.evidence,
                    "detail": finding.detail,
                    "fix": finding.fix,
                    "origin": str(finding.origin) if finding.origin else None,
                }
                for finding in scan.findings
            ],
        })

    def do_GET(self):
        if not self.allowed():
            return
        assets = {
            "/": ("offline.html", "text/html; charset=utf-8"),
            "/offline.css": ("offline.css", "text/css; charset=utf-8"),
            "/offline.js": ("offline.js", "text/javascript; charset=utf-8"),
        }
        if self.path in assets:
            filename, content_type = assets[self.path]
            self.send_content(HTTPStatus.OK, (ROOT / filename).read_bytes(), content_type)
        elif self.path == "/demo":
            self.send_scan(DEMO.name, DEMO.read_bytes())
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self.allowed():
            return
        path = urlsplit(self.path)
        if path.path != "/scan":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        name = parse_qs(path.query).get("name", [""])[0]
        if Path(name).suffix.lower() not in {".py", ".ipynb"}:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Pilih file .ipynb atau .py."})
            return
        if self.headers.get("Content-Type") != "application/octet-stream":
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Format unggahan tidak didukung."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if size <= 0 or size > MAX_BYTES:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Pilih file yang berisi kode, maksimum 5 MB."})
            return
        try:
            content = self.rfile.read(size)
        except TimeoutError:
            self.send_json(HTTPStatus.REQUEST_TIMEOUT, {"error": "Waktu unggah habis. Coba lagi."})
            return
        if len(content) != size:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Unggahan tidak lengkap. Coba lagi."})
            return
        self.send_scan(name, content)

    def log_message(self, format, *args):
        # Avoid printing uploaded filenames and request paths in the launcher.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Tampilkan alamat tanpa membuka browser.")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Kaggle Leakage Checker siap. Buka {url}", flush=True)
        print("Biarkan jendela ini terbuka. Tutup jendela atau tekan Ctrl+C untuk berhenti.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
