"""Contract test: talks to the image the way Selenium Dynamic Grid does.

Usage: python3 -I tests/contract.py IMAGE [unittest options]
Needs Docker and the standard library only. The image must be present locally.
"""

import base64
import http.client
import io
import json
import subprocess
import sys
import time
import unittest
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PAGE_URL = "http://127.0.0.1:8000/"
ELEMENT_KEY = "element-6066-11e4-a52e-4f735466cecf"
PROCESSES = ("Xvfb", "WebKitWebDriver", "adapter.py")
KILL = """
import os, sys
for pid in filter(str.isdigit, os.listdir("/proc")):
    try:
        with open(f"/proc/{pid}/cmdline") as file:
            if int(pid) not in (1, os.getpid()) and sys.argv[1] in file.read():
                os.kill(int(pid), 9)
    except OSError:
        pass  # the process ended while the list was read
"""
CONNECT_TO_PAGES = "import socket; socket.create_connection(('127.0.0.1', 8000), 5)"
image = ""


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout.strip()


def wait_for(description, condition, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = condition()
        if result:
            return result
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {description}")


class Container:
    def __init__(self, *options):
        self.id = docker(
            "run", "--detach", "--shm-size", "2g", "--publish", "127.0.0.1::4444",
            "--volume", f"{TESTS_DIR}:/tests:ro", *options, image)
        self.port = int(docker("port", self.id, "4444/tcp").splitlines()[0].rsplit(":", 1)[1])

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            payload = None if body is None else json.dumps(body)
            connection.request(method, path, payload, headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def call(self, method, path, body=None, headers=None):
        status, payload = self.request(method, "/wd/hub" + path, body, headers)
        return status, json.loads(payload)["value"]

    def is_ready(self):
        try:
            return self.call("GET", "/status")[0] == 200
        except (OSError, http.client.HTTPException):
            return False

    def wait_until_ready(self):
        wait_for("the container to accept sessions", self.is_ready)
        return self

    def runs(self, *command):
        return subprocess.run(["docker", "exec", self.id, *command], capture_output=True).returncode == 0

    def state(self):
        status, code = docker("inspect", "--format", "{{.State.Status}} {{.State.ExitCode}}", self.id).split()
        return status, int(code)

    def remove(self):
        docker("rm", "--force", "--volumes", self.id)


class SessionTest(unittest.TestCase):
    """One container and one session, as Dynamic Grid runs them."""

    @classmethod
    def setUpClass(cls):
        cls.container = Container()
        cls.addClassCleanup(cls.container.remove)
        docker("exec", "--detach", cls.container.id, "python3", "-I", "/tests/pages.py")
        wait_for("the test pages", lambda: cls.container.runs("python3", "-I", "-c", CONNECT_TO_PAGES))
        cls.container.wait_until_ready()
        status, value = cls.container.call("POST", "/session", {"capabilities": {
            "alwaysMatch": {"browserName": "safari", "se:downloadsEnabled": True}}})
        assert status == 200, value
        cls.session = "/session/" + value["sessionId"]

    def setUp(self):
        self.command("DELETE", "/se/files")
        self.command("POST", "/url", {"url": PAGE_URL})

    def command(self, method, path, body=None, expected=200):
        status, value = self.container.call(method, self.session + path, body)
        self.assertEqual(status, expected, value)
        return value

    def element(self, selector):
        found = self.command("POST", "/element", {"using": "css selector", "value": selector})
        return "/element/" + found[ELEMENT_KEY]

    def click(self, selector):
        self.command("POST", self.element(selector) + "/click", {})

    def downloads(self):
        return {file["name"]: file["size"] for file in self.command("GET", "/se/files")["files"]}

    def test_runs_webkit(self):
        agent = self.command("POST", "/execute/sync", {"script": "return navigator.userAgent", "args": []})
        self.assertIn("AppleWebKit/", agent)
        self.assertNotIn("Chrome", agent)

    def test_works_without_the_grid_prefix(self):
        status, payload = self.container.request("GET", self.session + "/title")
        self.assertEqual((status, json.loads(payload)["value"]), (200, "contract"))

    def test_types_non_ascii_text(self):
        name = self.element("#name")
        self.command("POST", name + "/value", {"text": "Привет, 你好"})
        self.assertEqual(self.command("GET", name + "/property/value"), "Привет, 你好")

    def test_cookie_without_same_site_is_stored(self):
        self.command("POST", "/cookie", {"cookie": {"name": "plain", "value": "1"}})
        self.assertEqual(self.command("GET", "/cookie/plain")["value"], "1")

    def test_explicit_same_site_is_kept(self):
        self.command("POST", "/cookie", {"cookie": {"name": "strict", "value": "1", "sameSite": "Strict"}})
        self.assertEqual(self.command("GET", "/cookie/strict")["sameSite"], "Strict")

    def test_upload(self):
        path = self.command("POST", "/se/file", {"file": zipped({"привет.txt": "content"})})
        self.command("POST", self.element("#file") + "/value", {"text": path})
        content = self.element("#content")
        wait_for("the page to read the file",
                 lambda: self.command("GET", content + "/text") == "привет.txt: content")

    def test_upload_of_two_files_is_refused(self):
        self.command("POST", "/se/file", {"file": zipped({"a.txt": "a", "b.txt": "b"})}, expected=400)

    def test_download_in_both_formats(self):
        self.click("#quick")
        wait_for("the download", lambda: self.downloads() == {"quick.txt": 11})

        archive = self.command("POST", "/se/files", {"name": "quick.txt"})["contents"]
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(archive))) as files:
            self.assertEqual(files.read("quick.txt"), b"quick data\n")
        raw = self.container.request("POST", "/wd/hub" + self.session + "/se/files", {
            "name": "quick.txt", "format": "application/octet-stream"})
        self.assertEqual(raw, (200, b"quick data\n"))

        self.command("DELETE", "/se/files")
        self.assertEqual(self.downloads(), {})

    def test_unfinished_download_is_not_listed(self):
        """Regression: WebKitGTK keeps an empty file under the final name until the data is complete."""
        self.click("#slow")
        wait_for("the download to start", lambda: "slow.txt.wkdownload" in docker(
            "exec", self.container.id, "ls", "/opt/profile/Downloads"))
        self.assertEqual(self.downloads(), {})
        self.assertEqual(wait_for("the download to finish", self.downloads), {"slow.txt": 12000})

    def test_unknown_download_is_refused(self):
        self.command("POST", "/se/files", {"name": "../.config/user-dirs.dirs"}, expected=400)

    def test_screenshot(self):
        screenshot = base64.b64decode(self.command("GET", "/screenshot"))
        self.assertEqual(screenshot[:8], b"\x89PNG\r\n\x1a\n")

    def test_malformed_requests_get_a_webdriver_error(self):
        for path, body in (("/se/file", []), ("/se/file", {"file": None}), ("/se/files", []), ("/cookie", {"cookie": None})):
            with self.subTest(path=path, body=body):
                status, value = self.container.call("POST", self.session + path, body)
                self.assertIn(status, (400, 500))
                self.assertIn("error", value)
        status, value = self.container.call("GET", "/status", headers={"Content-Length": "abc"})
        self.assertEqual((status, value["error"]), (400, "invalid argument"))

    def test_second_session_is_refused(self):
        status, value = self.container.call("POST", "/session", {"capabilities": {}})
        self.assertEqual((status, value["error"]), (500, "session not created"))

    def test_runs_unprivileged(self):
        self.assertEqual(docker("exec", self.container.id, "id", "-u"), "1200")


class LifecycleTest(unittest.TestCase):
    def start(self, *options):
        container = Container(*options)
        self.addCleanup(container.remove)
        return container.wait_until_ready()

    def test_stops_at_once(self):
        container = self.start()
        started = time.monotonic()
        docker("stop", "--time", "10", container.id)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(container.state(), ("exited", 0))

    def test_survives_the_end_of_a_session(self):
        container = self.start()
        session = container.call("POST", "/session", {"capabilities": {}})[1]["sessionId"]
        container.call("DELETE", "/session/" + session)
        time.sleep(1)
        self.assertTrue(container.is_ready())

    def test_exits_when_a_process_dies(self):
        for process in PROCESSES:
            with self.subTest(process=process):
                container = self.start()
                docker("exec", "--detach", container.id, "python3", "-I", "-c", KILL, process)
                wait_for("the container to exit", lambda: container.state()[0] == "exited", timeout=5)
                self.assertEqual(container.state()[1], 1)

    def test_screen_size_is_configurable(self):
        container = self.start("--env", "SE_SCREEN_WIDTH=1000", "--env", "SE_SCREEN_HEIGHT=700")
        session = "/session/" + container.call("POST", "/session", {"capabilities": {}})[1]["sessionId"]
        size = container.call("POST", session + "/execute/sync", {
            "script": "return [screen.width, screen.height]", "args": []})[1]
        self.assertEqual(size, [1000, 700])


def zipped(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return base64.b64encode(buffer.getvalue()).decode()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    image = sys.argv.pop(1)
    unittest.main(verbosity=2)
