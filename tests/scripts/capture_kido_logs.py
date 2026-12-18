#!/usr/bin/env python3
"""Retain bounded, redacted guest console logs on an isolated CI worker."""

import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

LIMIT = 1024 * 1024
SECRET = re.compile(rb"(kido_(?:secret|key)=)[^\s\x00]+")


class Capture:
    def __init__(self, root, output):
        self.root, self.output = Path(root), Path(output)
        self.existing = set(self.root.glob("kido-*"))
        self.opened = {}
        self.output.mkdir(parents=True, exist_ok=True)

    def scan(self):
        for directory in self.root.glob("kido-*"):
            if directory in self.existing or directory.is_symlink():
                continue
            try:
                if directory.stat().st_uid != os.getuid():
                    continue
                for path in directory.glob("k/containers/*/*.log"):
                    if path.name not in ("console.log", "qemu.log") or path in self.opened:
                        continue
                    if any(part.is_symlink() for part in (path, path.parent, path.parent.parent, directory / "k")):
                        continue
                    source = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")
                    if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                        source.close()
                        continue
                    dest = self.output / (directory.name + "-" + path.parent.name + "-" + path.name)
                    self.opened[path] = [source, dest.open("wb"), b"", 0]
            except (FileNotFoundError, PermissionError):
                # The runner reclaims its scratch as soon as it exits.
                continue
        for stream in self.opened.values():
            self.read(stream)

    def read(self, stream, final=False):
        source, dest, pending, size = stream
        data = source.read(max(0, LIMIT - size))
        pending += data
        size += len(data)
        if final or size == LIMIT:
            complete, pending = pending, b""
        else:
            complete, separator, pending = pending.rpartition(b"\n")
            if separator:
                complete += separator
            else:
                pending, complete = pending, b""
        dest.write(SECRET.sub(rb"\1[REDACTED]", complete))
        dest.flush()
        stream[2:] = pending, size

    def close(self):
        self.scan()
        for stream in self.opened.values():
            self.read(stream, final=True)
            stream[0].close()
            stream[1].close()


def main():
    output, *command = sys.argv[1:]
    capture = Capture("/tmp", output)
    process = subprocess.Popen(command)
    signal.signal(signal.SIGTERM, lambda *_: process.terminate())
    try:
        while process.poll() is None:
            capture.scan()
            time.sleep(0.05)
        return process.returncode if process.returncode >= 0 else 128 - process.returncode
    finally:
        capture.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
