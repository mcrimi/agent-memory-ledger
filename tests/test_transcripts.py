import json

from helpers import StoreCase


class Transcripts(StoreCase):
    def write(self, name, rows):
        path = self.root / name
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return path

    def test_simple_format_is_archived_redacted_and_searchable(self):
        src = self.write("chat.jsonl", [
            {"meta": {"id": "abc123def456", "model": "some-model", "title": "Plan the week"}},
            {"role": "user", "text": "Plan my week. My key is sk-ant-abcdefghijklmnopqrstuvwxyz0123", "ts": "2026-12-01T09:00:00Z"},
            {"role": "assistant", "text": "Done. Nothing on Friday afternoon.", "tools": ["calendar: list events"]},
            {"role": "user", "text": "password: hunter2hunter2"},
        ])
        out = self.run_ok("add", str(src), "--agent", "my-assistant", "--uploader", "bot", script="transcripts.py")
        self.assertIn("added transcripts/my-assistant/2026-12/2026-12-01--plan-the-week--", out)
        files = list((self.root / "transcripts").rglob("*.md"))
        text = files[0].read_text()
        self.assertNotIn("sk-ant-abc", text)
        self.assertIn("[REDACTED:api-key]", text)
        self.assertNotIn("hunter2", text)
        self.assertIn("- `calendar: list events`", text)
        again = self.run_ok("add", str(src), "--agent", "my-assistant", "--uploader", "bot", script="transcripts.py")
        self.assertIn("unchanged", again)
        self.assertIn("1 transcripts checked, 0 locked, 0 problems", self.run_ok("check", script="transcripts.py"))
        self.assertIn("Friday", self.run_ok("search", "friday", "--context", "2", script="transcripts.py"))
        users = self.run_ok("read", "abc123", "--users-only", script="transcripts.py")
        self.assertIn("Plan my week", users)
        self.assertNotIn("Nothing on Friday", users)

    def test_check_catches_a_leaked_secret(self):
        src = self.write("c.jsonl", [{"role": "user", "text": "hello", "ts": "2026-12-02T10:00:00Z"}])
        self.run_ok("add", str(src), "--agent", "x", "--uploader", "bot", "--id", "s1", script="transcripts.py")
        path = next((self.root / "transcripts").rglob("*.md"))
        path.write_text(path.read_text() + "\nghp_" + "a" * 36 + "\n")
        result = self.run_cli("check", script="transcripts.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unredacted secret", result.stdout)

    def test_claude_code_session_is_parsed(self):
        src = self.write("session.jsonl", [
            {"type": "user", "sessionId": "0f0e0d0c-1111-2222-3333-444455556666", "cwd": "/tmp/p",
             "timestamp": "2026-12-03T08:00:00Z",
             "message": {"content": "<system-reminder>ignore</system-reminder>Fix the failing test"}},
            {"type": "assistant", "timestamp": "2026-12-03T08:00:05Z",
             "message": {"model": "a-model", "content": [{"type": "text", "text": "Looking."},
                                                          {"type": "tool_use", "name": "Bash",
                                                           "input": {"command": "pytest -q"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "1 failed"}]}},
        ])
        out = self.run_ok("ingest", str(src), "--agent", "claude-code", "--uploader", "bot", "-v",
                          script="transcripts.py")
        self.assertIn("added", out)
        text = next((self.root / "transcripts" / "claude-code").rglob("*.md")).read_text()
        self.assertIn("Fix the failing test", text)
        self.assertNotIn("ignore", text)
        self.assertNotIn("1 failed", text)
        self.assertIn("- `Bash: pytest -q`", text)

    def test_unregistered_uploader_is_refused(self):
        src = self.write("c.jsonl", [{"role": "user", "text": "hi"}])
        result = self.run_cli("add", str(src), "--agent", "x", "--uploader", "ghost", script="transcripts.py")
        self.assertIn("Unregistered uploader", result.stderr)

    def test_unreadable_stored_transcript_does_not_abort_add(self):
        # First, add a valid transcript with a specific session ID
        src = self.write("valid.jsonl", [
            {"meta": {"id": "session123abc"}},
            {"role": "user", "text": "First message", "ts": "2026-12-04T10:00:00Z"},
        ])
        out = self.run_ok("add", str(src), "--agent", "test-agent", "--uploader", "bot", script="transcripts.py")
        self.assertIn("added", out)

        # Create an unreadable file with the same short ID suffix (last 10 chars: "sion123abc")
        # This simulates a git-crypt locked file or a file with no header
        transcripts_dir = self.root / "transcripts" / "test-agent"
        unreadable = next(transcripts_dir.rglob("*.md")).parent / "2026-12-04--broken--sion123abc.md"
        unreadable.write_text("This file has no valid header and will cause read_meta to fail\n")

        # Now try to add another transcript with the same session ID
        # This should skip the unreadable file and complete successfully
        src2 = self.write("updated.jsonl", [
            {"meta": {"id": "session123abc"}},
            {"role": "user", "text": "First message", "ts": "2026-12-04T10:00:00Z"},
            {"role": "assistant", "text": "Updated response"},
        ])
        result = self.run_cli("add", str(src2), "--agent", "test-agent", "--uploader", "bot", script="transcripts.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("updated", result.stdout)
        self.assertIn("skip", result.stderr)
        self.assertIn("broken", result.stderr)
