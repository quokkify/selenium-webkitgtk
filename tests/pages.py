"""Pages for contract.py. Runs inside the tested container, so the browser needs no network."""

import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = b"""<!doctype html>
<title>contract</title>
<style>body { background: #abcdef } a { display: block; font-family: sans-serif }</style>
<a id="quick" href="/quick.txt">Quick</a>
<a id="slow" href="/slow.txt">Slow</a>
<input id="name">
<input id="file" type="file">
<p id="content"></p>
<script>
  document.getElementById("file").onchange = async ({ target }) => {
    const [file] = target.files;
    document.getElementById("content").textContent = `${file.name}: ${await file.text()}`;
  };
</script>
"""
CHUNKS = 6
# WebKitGTK buffers the first bytes to sniff the type, so a tiny chunk would not start the download.
CHUNK = b"slow data\n" * 200


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/quick.txt":
            self.start(b"quick data\n", "quick.txt")
            self.wfile.write(b"quick data\n")
        elif self.path == "/slow.txt":
            self.start(CHUNK * CHUNKS, "slow.txt")
            for _ in range(CHUNKS):
                self.wfile.write(CHUNK)
                self.wfile.flush()
                time.sleep(0.5)
        else:
            self.start(PAGE, None)
            self.wfile.write(PAGE)

    def start(self, body, attachment):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if attachment else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if attachment:
            self.send_header("Content-Disposition", f"attachment; filename={attachment}")
        self.end_headers()


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8000), Pages).serve_forever()
