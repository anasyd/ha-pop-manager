"""Local forced-command tests. Never start SSH or access a real model."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).parent / "tools/pop-manager.sh"


class PopManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "meminfo").write_text("MemFree: 1024 kB\nMemAvailable: 4096 kB\n")
        self.script = SCRIPT.read_text().replace("cd /data/cactus-test", "cd .").replace(
            "/proc/meminfo", "./meminfo"
        )

    def invoke(self, command, success=True):
        result = subprocess.run(
            ["sh", "-c", self.script], cwd=self.root, input=b"test\0stream",
            env={**os.environ, "SSH_ORIGINAL_COMMAND": command}, capture_output=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout

    def stage(self, model, data):
        (self.root / (model + ".next")).write_bytes(data)
        (self.root / (model + ".next.sha256")).write_text(hashlib.sha256(data).hexdigest())

    def test_workers_and_allowlist(self):
        for name in ("needle", "whistle"):
            worker = self.root / (name + "-worker")
            worker.write_text('#!/bin/sh\n[ "$LD_LIBRARY_PATH" = . ] || exit 1\ncat\n')
            worker.chmod(0o700)
            self.assertEqual(self.invoke(name), b"test\0stream")
        for command in ("", "needle ", "status\ntouch bad", "update $(touch bad)",
                        "whistle; touch bad", "restart needle", "install ../needle"):
            self.invoke(command, False)
        self.assertFalse((self.root / "bad").exists())

    def test_lifecycle(self):
        for name, model in (("needle", "needle3.cact"), ("whistle", "whistle.cact")):
            path = self.root / model
            self.stage(model, b"old")
            status = json.loads(self.invoke("status"))
            self.assertEqual(status["memory_available_mb"], 4)
            self.assertIsInstance(status["storage_available_mb"], int)
            self.assertEqual(status["models"][name]["actions"], ["install"])
            self.invoke("update " + name, False)
            old = json.loads(self.invoke("install " + name))["models"][name]
            self.assertEqual(old["actions"], ["restart"])
            inode = path.stat().st_ino
            self.stage(model, b"new")
            self.invoke("install " + name, False)
            new = json.loads(self.invoke("update " + name))["models"][name]
            self.assertIn("rollback", new["actions"])
            self.assertNotEqual(new["version"], old["version"])
            self.assertEqual(path.read_bytes(), b"new")
            self.assertEqual((self.root / (model + ".previous")).stat().st_ino, inode)
            self.assertEqual(json.loads(self.invoke("rollback " + name))["models"][name], old)
            self.assertEqual(path.read_bytes(), b"old")
            self.invoke("rollback " + name, False)

    def test_failed_update_preserves_both_versions(self):
        live = self.root / "needle3.cact"
        backup = self.root / "needle3.cact.previous"
        live.write_bytes(b"live")
        backup.write_bytes(b"backup")
        self.stage(live.name, b"valid")
        lock = self.root / ".pop-manager.lock"
        lock.mkdir()
        self.invoke("update needle", False)
        lock.rmdir()
        staged = self.root / "needle3.cact.next"
        staged.write_bytes(b"corrupt")
        self.invoke("update needle", False)
        staged.unlink()
        staged.symlink_to(live)
        self.invoke("update needle", False)
        self.assertEqual((live.read_bytes(), backup.read_bytes()), (b"live", b"backup"))
