import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WRAPPER = REPO / "skills" / "personal-memory" / "scripts" / "mem"


class StoreCase(unittest.TestCase):
    """A fresh store in a temp folder with an owner and one agent registered."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        for name in ("memory.py", "semantic.py", "transcripts.py"):
            shutil.copy(REPO / name, self.root / name)
        (self.root / "memories").mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")}
        self.run_ok("register", "owner", "--type", "person", "--name", "Owner")
        self.run_ok("register", "bot", "--type", "agent", "--name", "Bot", "--model", "unknown")

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_cli(self, *args, stdin=None, script="memory.py", env=None):
        return subprocess.run([sys.executable, str(self.root / script), *args], input=stdin,
                              capture_output=True, text=True, cwd=self.root, env={**self.env, **(env or {})})

    def run_ok(self, *args, **kw):
        result = self.run_cli(*args, **kw)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def add(self, topic, text, *extra, kind="statement"):
        out = self.run_ok("add", topic, "--source", "owner", "--recorder", "bot", "--kind", kind,
                          "--ref", "test", "--text", text, *extra)
        return out.strip().split("--")[-1][:-len(".md")]
