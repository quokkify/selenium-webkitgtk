"""Makes WebKitWebDriver look like a Selenium standalone container to Dynamic Grid.

Dynamic Grid talks to every browser container at http://<ip>:4444/wd/hub, and Selenium clients
move files through the /se/file and /se/files extensions. WebKitWebDriver supports none of that,
so this adapter strips the prefix, handles the files itself and relays everything else.
"""

import base64
import binascii
import http.client
import io
import json
import os
import re
import tempfile
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LISTEN_PORT = 4444
DRIVER_PORT = int(os.environ["WEBKIT_DRIVER_PORT"])
DRIVER_TIMEOUT_SECONDS = 300
PREFIX = "/wd/hub"
UPLOAD_PATH = re.compile(r"^/session/[^/]+/se/file$")
COOKIE_PATH = re.compile(r"^/session/[^/]+/cookie$")
DOWNLOADS_PATH = re.compile(r"^/session/[^/]+/se/files$")
DOWNLOADS_DIR = Path.home() / "Downloads"
UNFINISHED_SUFFIX = ".wkdownload"
JSON_TYPE = "application/json; charset=utf-8"
BINARY_TYPE = "application/octet-stream"


def adapt_new_session(body):
    """Drop browserName: Grid routes by "safari", while the driver only accepts "MiniBrowser"."""
    payload = json.loads(body)
    capabilities = payload.get("capabilities", {})
    for candidate in [capabilities.get("alwaysMatch"), *capabilities.get("firstMatch", [])]:
        if candidate:
            candidate.pop("browserName", None)
    return json.dumps(payload).encode()


def adapt_cookie(body):
    """Default sameSite to Lax, as browsers do: the driver reports success but drops cookies without it."""
    payload = json.loads(body)
    payload["cookie"].setdefault("sameSite", "Lax")
    return json.dumps(payload).encode()


def store_upload(body):
    archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(json.loads(body)["file"])))
    files = [entry for entry in archive.infolist() if not entry.is_dir()]
    if len(files) != 1:
        raise ValueError(f"Expected exactly 1 uploaded file, got {len(files)}")
    return archive.extract(files[0], tempfile.mkdtemp(prefix="upload-"))


def finished_downloads():
    """Skip partial data and the empty file that WebKitGTK keeps under the final name until the data is complete."""
    files = [file for file in DOWNLOADS_DIR.iterdir() if file.is_file()]
    unfinished = {file.stem for file in files if file.suffix == UNFINISHED_SUFFIX}
    return [file for file in files if file.suffix != UNFINISHED_SUFFIX and file.name not in unfinished]


def find_download(name):
    for file in finished_downloads():
        if file.name == name:
            return file
    raise ValueError(f"Cannot find downloaded file {name!r}")


def describe(file):
    stat = file.stat()
    return {
        "name": file.name,
        "creationTime": int(stat.st_ctime * 1000),
        "lastModifiedTime": int(stat.st_mtime * 1000),
        "size": stat.st_size,
    }


def zip_base64(file):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(file, file.name)
    return base64.b64encode(buffer.getvalue()).decode()


class Adapter(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle_command(self):
        path = self.path.removeprefix(PREFIX) or "/"
        try:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.command == "POST" and UPLOAD_PATH.match(path):
                self.reply_json(200, store_upload(body))
            elif DOWNLOADS_PATH.match(path):
                self.handle_downloads(body)
            elif self.command == "POST" and path == "/session":
                self.relay(path, adapt_new_session(body))
            elif self.command == "POST" and COOKIE_PATH.match(path):
                self.relay(path, adapt_cookie(body))
            else:
                self.relay(path, body)
        except (ValueError, KeyError, binascii.Error, zipfile.BadZipFile) as error:
            self.reply_error(400, "invalid argument", error)
        except Exception as error:  # the client must get a WebDriver error, not a dropped connection
            self.reply_error(500, "unknown error", repr(error))

    do_GET = do_POST = do_DELETE = handle_command

    def handle_downloads(self, body):
        if self.command == "GET":
            files = [describe(file) for file in finished_downloads()]
            self.reply_json(200, {"names": [file["name"] for file in files], "files": files})
        elif self.command == "DELETE":
            for file in finished_downloads():
                file.unlink()
            self.reply_json(200, None)
        else:
            request = json.loads(body)
            file = find_download(request["name"])
            if request.get("format") == BINARY_TYPE:
                self.reply(200, file.read_bytes(), BINARY_TYPE)
            else:
                self.reply_json(200, {"filename": file.name, "file": describe(file), "contents": zip_base64(file)})

    def relay(self, path, body):
        connection = http.client.HTTPConnection("127.0.0.1", DRIVER_PORT, timeout=DRIVER_TIMEOUT_SECONDS)
        try:
            connection.request(self.command, path, body or None, {"Content-Type": "application/json"})
            response = connection.getresponse()
            status, payload = response.status, response.read()
        except (OSError, http.client.HTTPException) as error:
            self.reply_error(503, "unknown error", error)
            return
        finally:
            connection.close()
        self.reply(status, payload)

    def reply_json(self, status, value):
        self.reply(status, json.dumps({"value": value}).encode())

    def reply_error(self, status, code, error):
        self.reply_json(status, {"error": code, "message": f"webkitgtk adapter: {error}", "stacktrace": ""})

    def reply(self, status, body, content_type=JSON_TYPE):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("0.0.0.0", LISTEN_PORT), Adapter).serve_forever()
