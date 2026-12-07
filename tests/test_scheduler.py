import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import REPO

FAKE_AGENT = """#!/bin/sh
# Records how it was called, then acts like an agent that wrote one file and committed it.
python3 -c 'import json,sys;print(json.dumps(sys.argv[1:]))' "$@" > "$FAKE_LOG"
echo "agent ran" > agent-output-$$.txt
git add agent-output-$$.txt && git commit -q -m "Agent change"
"""


def sh(*args, cwd, env=None, check=True):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode:
        raise AssertionError(f"{args}: {r.stderr}{r.stdout}")
    return r


class Scheduler(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.remote = self.tmp / "remote.git"
        sh("git", "init", "-q", "--bare", "-b", "main", str(self.remote), cwd=self.tmp)
        self.repo = self.tmp / "memory"
        self.repo.mkdir()
        for name in ("memory.py", "transcripts.py", "semantic.py"):
            shutil.copy(REPO / name, self.repo)
        for name in ("actors", "memories", "scripts", "prompts", "skills"):
            shutil.copytree(REPO / name, self.repo / name)
        shutil.copy(REPO / ".gitignore", self.repo)
        for cmd in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                    ("config", "user.name", "T"), ("add", "-A"), ("commit", "-qm", "init"),
                    ("remote", "add", "origin", str(self.remote)), ("push", "-q", "-u", "origin", "main")):
            sh("git", *cmd, cwd=self.repo)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "agent.log"
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("MEMORY_", "GEMINI"))}
        self.env.update(PATH=f"{self.bin}:{os.environ['PATH']}", HOME=str(self.home), FAKE_LOG=str(self.log),
                        MEMORY_HOME=str(self.repo), MEMORY_LOCK_WAIT="0")
        for name in ("claude", "codex", "gemini"):
            f = self.bin / name
            f.write_text(FAKE_AGENT)
            f.chmod(0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def job(self, name, **extra):
        env = dict(self.env, **extra)
        return subprocess.run(["sh", str(self.repo / "scripts" / "run-job.sh"), name], cwd=self.tmp,
                              capture_output=True, text=True, env=env)

    def remote_log(self):
        return sh("git", "--git-dir", str(self.remote), "log", "--format=%s", cwd=self.tmp).stdout.split("\n")

    def test_claude_runs_the_sweep_prompt_with_scoped_permissions_and_does_not_push(self):
        r = self.job("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        args = json.loads(self.log.read_text())
        self.assertEqual(args[0], "-p")
        self.assertIn("nightly memory sweep", args[1])
        self.assertIn("Archive the full transcripts", args[1])
        self.assertIn(str(self.repo / "skills/personal-memory/scripts/mem"), args[1], "MEM is replaced")
        self.assertNotIn("```", args[1])
        self.assertIn("--permission-mode", args)
        self.assertIn("dontAsk", args)
        self.assertTrue(any(a.startswith("Read,Write,Edit,Bash(git *)") for a in args))
        self.assertNotIn("Agent change", self.remote_log(), "no push without opt-in")

    def test_push_is_opt_in_uses_rebase_and_never_force(self):
        r = self.job("cleanup", MEMORY_PUSH="1")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("Agent change", self.remote_log())
        self.assertNotIn("force", (REPO / "scripts" / "run-job.sh").read_text().replace("never --force", ""))

    def test_push_survives_a_remote_that_moved(self):
        other = self.tmp / "other"
        sh("git", "clone", "-q", str(self.remote), str(other), cwd=self.tmp)
        sh("git", "config", "user.email", "o@example.com", cwd=other)
        sh("git", "config", "user.name", "O", cwd=other)
        (other / "elsewhere.txt").write_text("x")
        sh("git", "add", "-A", cwd=other)
        sh("git", "commit", "-qm", "Other machine", cwd=other)
        sh("git", "push", "-q", cwd=other)
        # The fake agent commits on a repo that the runner already pulled, so move the remote after the pull.
        (self.bin / "claude").write_text(FAKE_AGENT + f"""
cd {other} && echo y > late.txt && git add -A && git commit -q -m "Late change" && git push -q
""")
        r = self.job("sweep", MEMORY_PUSH="1")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        log = self.remote_log()
        self.assertIn("Agent change", log)
        self.assertIn("Late change", log)

    def test_codex_and_gemini_flags(self):
        self.assertEqual(self.job("sweep", MEMORY_AGENT="codex").returncode, 0)
        args = json.loads(self.log.read_text())
        self.assertEqual(args[:3], ["exec", "--sandbox", "workspace-write"])
        self.assertIn("nightly memory sweep", args[3])
        self.assertEqual(self.job("cleanup", MEMORY_AGENT="gemini").returncode, 0)
        args = json.loads(self.log.read_text())
        self.assertEqual(args[0], "-p")
        self.assertIn("--approval-mode=yolo", args)
        self.assertIn("weekly memory cleanup", args[1])

    def test_custom_agent_args_replace_the_defaults(self):
        self.assertEqual(self.job("sweep", MEMORY_AGENT_ARGS="--permission-mode acceptEdits").returncode, 0)
        args = json.loads(self.log.read_text())
        self.assertIn("acceptEdits", args)
        self.assertNotIn("dontAsk", args)

    def test_a_live_lock_skips_the_job_and_a_stale_lock_is_cleared(self):
        lock = self.repo / ".git" / "memory-job.lock"
        lock.mkdir()
        holder = subprocess.Popen(["sleep", "30"])
        try:
            (lock / "pid").write_text(str(holder.pid))
            r = self.job("sweep")
            self.assertEqual(r.returncode, 0)
            self.assertIn("another job is running", r.stdout)
            self.assertFalse(self.log.exists(), "the agent never started")
        finally:
            holder.kill()
            holder.wait()
        r = self.job("sweep")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("removing stale lock", r.stdout)
        self.assertTrue(self.log.exists())
        self.assertFalse(lock.exists(), "the lock is released at the end")

    def test_transcripts_job_commits_only_transcripts_and_pushes(self):
        project = self.home / ".claude" / "projects" / "p"
        project.mkdir(parents=True)
        rows = [{"type": "user", "sessionId": "aaaa1111-0000-0000-0000-000000000001", "cwd": "/tmp/p",
                 "timestamp": "2099-01-01T08:00:00Z", "message": {"content": "Plan the week"}},
                {"type": "assistant", "timestamp": "2099-01-01T08:00:05Z",
                 "message": {"model": "m", "content": [{"type": "text", "text": "Done."}]}}]
        (project / "s.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        (self.repo / "memories" / "notes.txt").write_text("unrelated change")
        r = self.job("transcripts", MEMORY_PUSH="1", MEMORY_SINCE="2098-12-30")
        self.assertEqual(r.returncode, 3, "an unrelated uncommitted change blocks the push")
        self.assertIn("uncommitted changes", r.stdout)
        committed = sh("git", "show", "--name-only", "--format=%s", "HEAD", cwd=self.repo).stdout
        self.assertIn("Add transcripts through", committed)
        self.assertIn("transcripts/claude-code/2099-01/", committed)
        self.assertNotIn("notes.txt", committed)
        (self.repo / "memories" / "notes.txt").unlink()
        r = self.job("transcripts", MEMORY_PUSH="1", MEMORY_SINCE="2098-12-30")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("no new transcripts", r.stdout)
        self.assertTrue(any(s.startswith("Add transcripts through") for s in self.remote_log()))

    def test_check_job_runs_without_an_agent(self):
        r = self.job("check", PATH=os.environ["PATH"])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("valid records", r.stdout)

    def test_every_prompt_has_a_text_block_and_names_a_registered_actor(self):
        import re
        for name, actor in (("dream-sweep", "dream-sweep"), ("cleanup", "weekly-cleanup"),
                            ("transcripts-push", "dream-sweep")):
            body = (REPO / "prompts" / f"{name}.md").read_text()
            m = re.search(r"```text\n(.*?)```", body, re.S)
            self.assertTrue(m, name)
            self.assertIn(actor, m.group(1))
            self.assertTrue((REPO / "actors" / f"{actor}.json").is_file())


if __name__ == "__main__":
    unittest.main()
