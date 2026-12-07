import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO


class Install(unittest.TestCase):
    def test_links_skill_and_hooks_then_uninstalls(self):
        with tempfile.TemporaryDirectory() as home:
            home = Path(home)
            (home / ".claude").mkdir()
            env = dict({k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")}, HOME=str(home))
            settings = home / ".claude" / "settings.json"
            settings.write_text(json.dumps({"theme": "dark", "hooks": {"SessionStart": [
                {"hooks": [{"type": "command", "command": "echo hi"}]}]}}))
            out = subprocess.run(["sh", str(REPO / "install.sh"), "--hooks"], env=env,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            link = home / ".claude" / "skills" / "personal-memory"
            self.assertTrue(link.is_symlink())
            self.assertIn("skipped", out.stdout, "agents that are not installed are skipped")
            data = json.loads(settings.read_text())
            self.assertEqual(data["theme"], "dark")
            commands = [h["command"] for g in data["hooks"]["SessionStart"] for h in g["hooks"]]
            self.assertIn("echo hi", commands)
            self.assertTrue(any(c.endswith("mem\" context") for c in commands))
            again = subprocess.run(["sh", str(REPO / "install.sh"), "--hooks"], env=env, capture_output=True, text=True)
            self.assertEqual(again.returncode, 0, again.stderr)
            data = json.loads(settings.read_text())
            self.assertEqual(len(data["hooks"]["SessionStart"]), 2, "installing twice adds nothing")
            hook = subprocess.run(["sh", "-c", data["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]],
                                  input='{"prompt": "hello"}', capture_output=True, text=True, env=env)
            self.assertEqual(hook.returncode, 0, hook.stderr)
            subprocess.run(["sh", str(REPO / "install.sh"), "--uninstall"], env=env, check=True, capture_output=True)
            self.assertFalse(link.exists())
            data = json.loads(settings.read_text())
            self.assertEqual(data["hooks"], {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}]})
