import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import REPO

GIT_CRYPT = shutil.which("git-crypt")


def sh(*args, cwd):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(f"{args} failed: {result.stderr}{result.stdout}")
    return result.stdout


@unittest.skipUnless(GIT_CRYPT, "git-crypt not installed")
class GitCrypt(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "memory"
        self.repo.mkdir()
        for name in ("memory.py", "transcripts.py"):
            shutil.copy(REPO / name, self.repo)
        for name in ("actors", "memories", "scripts"):
            shutil.copytree(REPO / name, self.repo / name)
        sh("git", "init", "-q", "-b", "main", cwd=self.repo)
        sh("git", "config", "user.email", "test@example.com", cwd=self.repo)
        sh("git", "config", "user.name", "Test", cwd=self.repo)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def mem(self, cwd, *args):
        return sh(sys.executable, "memory.py", *args, cwd=cwd)

    def test_identity_is_ciphertext_in_git_and_plain_when_unlocked(self):
        sh("sh", "scripts/encrypt.sh", "init", cwd=self.repo)
        sh("git", "commit", "-qm", "Encrypt identity and transcripts", cwd=self.repo)
        self.mem(self.repo, "add", "identity/allergies", "--source", "owner", "--recorder", "dream-sweep",
                 "--kind", "quote", "--ref", "t", "--text", "Allergic to peanuts")
        self.mem(self.repo, "add", "preferences/tea", "--source", "owner", "--recorder", "dream-sweep",
                 "--kind", "statement", "--ref", "t", "--text", "Green tea")
        sh("git", "add", "-A", cwd=self.repo)
        sh("git", "commit", "-qm", "Add two records", cwd=self.repo)
        self.assertIn("None committed in plain text", sh("sh", "scripts/encrypt.sh", "verify", cwd=self.repo))
        secret = next(p for p in sh("git", "ls-files", cwd=self.repo).split() if "identity/allergies" in p)
        blob = subprocess.run(["git", "show", f"HEAD:{secret}"], cwd=self.repo, capture_output=True).stdout
        self.assertTrue(blob.startswith(b"\x00GITCRYPT\x00"))
        self.assertNotIn(b"peanuts", blob)
        tea = next(p for p in sh("git", "ls-files", cwd=self.repo).split() if "tea" in p)
        self.assertIn("Green tea", sh("git", "show", f"HEAD:{tea}", cwd=self.repo))

        key = self.tmp / "memory.key"
        refused = subprocess.run(["sh", "scripts/encrypt.sh", "export-key", str(self.repo / "k.key")],
                                 cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0, "the key must never land inside the repo")
        sh("sh", "scripts/encrypt.sh", "export-key", str(key), cwd=self.repo)

        clone = self.tmp / "clone"
        sh("git", "clone", "-q", str(self.repo), str(clone), cwd=self.tmp)
        self.assertIn("1 locked (encrypted)", self.mem(clone, "check"))
        self.assertIn("plus 1 encrypted records locked", self.mem(clone, "context"))
        self.assertIn("Green tea", self.mem(clone, "search", "tea"))
        self.assertIn("locked in this checkout", self.mem(clone, "search", "peanuts", "--category", "identity"))

        sh("sh", "scripts/encrypt.sh", "unlock", str(key), cwd=clone)
        self.assertIn("2 valid records", self.mem(clone, "check"))
        self.assertIn("identity/allergies", self.mem(clone, "search", "peanuts", "--category", "identity"))
