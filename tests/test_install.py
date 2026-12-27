"""The installation, also on somebody else's PC. Nothing is downloaded: the files come from a little server in here."""
import hashlib
import http.server
import io
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import install
from voicecontrol import settings

DATA = bytes(range(256)) * 20000  # 5 MB
RIGHT = hashlib.sha256(DATA).hexdigest()


class Server(http.server.BaseHTTPRequestHandler):
    """Breaks off after so many bytes, as often as cuts says."""
    cuts, ranges, asked = 0, True, []

    def do_GET(self):
        start = int(re.search(r"\d+", self.headers["Range"])[0]) if self.headers["Range"] and Server.ranges else 0
        Server.asked.append(start)
        if start >= len(DATA):
            return self.send_error(416)
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        part = DATA[start:]
        if Server.cuts:
            Server.cuts -= 1
            part = part[:2 << 20]
        self.wfile.write(part)

    def log_message(self, *_):
        pass


class DownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/file"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "model.bin"
        self.partial = self.target.with_name("model.bin.part")
        Server.cuts, Server.ranges, Server.asked = 0, True, []
        for patch in (mock.patch.object(install.time, "sleep"), mock.patch("builtins.print")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_goes_on_after_the_connection_broke(self):
        Server.cuts = 2
        install.download(self.url, self.target, RIGHT)
        self.assertEqual(self.target.read_bytes(), DATA)
        self.assertEqual(len(Server.asked), 3)
        self.assertGreater(Server.asked[2], Server.asked[1])  # Not from the beginning.
        self.assertFalse(self.partial.exists())

    def test_goes_on_after_the_installation_was_stopped(self):
        self.partial.write_bytes(DATA[:3_000_000])
        install.download(self.url, self.target, RIGHT)
        self.assertEqual((self.target.read_bytes() == DATA, Server.asked), (True, [3_000_000]))
        self.target.unlink()
        self.partial.write_bytes(DATA)  # It was complete, only not renamed yet.
        install.download(self.url, self.target, RIGHT)
        self.assertEqual(self.target.read_bytes(), DATA)

    def test_a_server_that_cannot_go_on_starts_from_the_beginning(self):
        Server.ranges = False
        self.partial.write_bytes(b"x" * 1000)
        install.download(self.url, self.target, RIGHT)
        self.assertEqual(self.target.read_bytes(), DATA)

    def test_a_damaged_file_is_never_used(self):
        with self.assertRaises(install.Problem):
            install.download(self.url, self.target, "0" * 64)
        self.assertFalse(self.target.exists() or self.partial.exists())

    def test_without_internet_it_gives_up_after_some_tries(self):
        with mock.patch.object(install.urllib.request, "urlopen", side_effect=OSError("no internet")), self.assertRaises(OSError):
            install.download(self.url, self.target, RIGHT)
        self.assertEqual(install.time.sleep.call_count, install.TRIES - 1)


class OtherPcTests(unittest.TestCase):
    def check(self, telugu=False, folder=Path("C:/Jarvis"), free=100e9, card=8.0, kind="AMD64"):
        with mock.patch.object(install, "APP_DIR", folder), mock.patch.object(install.shutil, "disk_usage", lambda _: SimpleNamespace(free=free)), \
                mock.patch.object(install, "graphics_memory", lambda: card), mock.patch("platform.machine", lambda: kind), mock.patch("sys.stdout", io.StringIO()) as said:
            install.check_pc(telugu)
        return said.getvalue()

    def test_says_what_will_not_work_before_downloading(self):
        self.assertIn("will be quick", self.check())
        self.assertIn("only 4 GB", self.check(card=4.0))
        self.assertIn("he will be slow", self.check(card=0.0))
        for wrong, words in (({"folder": Path("C:/Users/రవి/Jarvis")}, "English"), ({"free": 9e9}, "9 GB"), ({"free": 16e9, "telugu": True}, "17 GB"), ({"kind": "ARM64"}, "ARM")):
            with self.assertRaisesRegex(install.Problem, words):
                self.check(**wrong)

    def test_the_two_questions(self):
        for answers, name, telugu in ((["", "y"], "Boss", True), (["Ravi", "x", "", "No"], "Ravi", False), (["{evil}", "రవి", "Miss O'Neil", "Y"], "Miss O'Neil", True)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(settings, "SETTINGS_FILE", Path(folder) / "settings.json"), \
                    mock.patch("builtins.input", side_effect=answers), mock.patch("builtins.print"):
                install.ask_new_user()
                again = install.ask_new_user()  # The second time there is nothing to ask.
            self.assertEqual((again.call_me, again.telugu), (name, telugu))

    def test_the_large_nvidia_packages_only_with_such_a_card(self):
        for card in (0.0, 8.0):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(install, "TEMP_DIR", Path(folder)), mock.patch.object(install, "graphics_memory", lambda: card), \
                    mock.patch.object(install.subprocess, "run") as run, mock.patch("builtins.print"):
                install.install_packages()
                wanted = (Path(folder) / "packages.txt").read_text()
            self.assertEqual("nvidia" in wanted, bool(card))
            self.assertIn("faster-whisper", wanted)
            self.assertIn("-c", run.call_args[0][0])

    def test_every_package_has_an_exact_version(self):
        exact = {line.split("==")[0].lower().replace("_", "-") for line in (install.APP_DIR / "constraints.txt").read_text().splitlines()}
        for line in (install.APP_DIR / "requirements.txt").read_text().splitlines():
            self.assertIn(line.split("==")[0].lower().replace("_", "-"), exact)


if __name__ == "__main__":
    unittest.main()
