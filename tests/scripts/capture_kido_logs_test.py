import tempfile
from pathlib import Path
import unittest

from capture_kido_logs import Capture, LIMIT


class CaptureTest(unittest.TestCase):
    def test_redaction_survives_split_writes_and_deleted_scratch(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as output:
            capture = Capture(root, output)
            logs = Path(root) / "kido-new/k/containers/one"
            logs.mkdir(parents=True)
            console = logs / "console.log"
            console.write_bytes(b"boot kido_secret=private-")
            capture.scan()
            with console.open("ab") as file:
                file.write(b"value kido_key=public-key\npanic: meaningful diagnostic\n")
            console.unlink()
            capture.close()
            text = next(Path(output).glob("*.log")).read_text()
            self.assertEqual(text, "boot kido_secret=[REDACTED] kido_key=[REDACTED]\npanic: meaningful diagnostic\n")

    def test_existing_scratch_and_private_files_are_not_collected(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as output:
            old = Path(root) / "kido-old/k/containers/old"
            old.mkdir(parents=True)
            (old / "console.log").write_text("old log")
            capture = Capture(root, output)
            new = Path(root) / "kido-new/k/containers/new"
            new.mkdir(parents=True)
            (new / "qemu.cfg").write_text("private secret")
            (new / "key").write_text("private key")
            (new / "console.log").symlink_to(new / "key")
            capture.close()
            self.assertFalse(list(Path(output).iterdir()))

    def test_log_size_is_bounded(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as output:
            capture = Capture(root, output)
            logs = Path(root) / "kido-new/k/containers/one"
            logs.mkdir(parents=True)
            (logs / "console.log").write_bytes(b"x" * (LIMIT * 2))
            capture.scan()
            capture.scan()
            capture.close()
            self.assertEqual(next(Path(output).glob("*.log")).stat().st_size, LIMIT)
