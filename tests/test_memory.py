"""Run all tests with: python3 -m unittest discover tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import REPO, WRAPPER, StoreCase


class Records(StoreCase):
    def test_supersede_and_history(self):
        first = self.add("preferences/coffee", "Likes espresso")
        refused = self.run_cli("add", "preferences/coffee", "--source", "owner", "--recorder", "bot",
                               "--kind", "statement", "--ref", "t", "--text", "x")
        self.assertIn("--supersedes", refused.stderr)
        no_reason = self.run_cli("add", "preferences/coffee", "--source", "owner", "--recorder", "bot",
                                 "--kind", "statement", "--ref", "t", "--text", "x", "--supersedes", first)
        self.assertNotEqual(no_reason.returncode, 0)
        self.add("preferences/coffee", "Likes filter coffee", "--supersedes", first, "--because", "Owner said so")
        current = self.run_ok("read", "preferences/coffee")
        self.assertIn("filter", current)
        self.assertNotIn("espresso", current)
        self.assertIn("espresso", self.run_ok("read", "preferences/coffee", "--history"))
        self.assertEqual(len(list((self.root / "memories" / "preferences").glob("coffee--*.md"))), 2,
                         "old versions are kept as files")

    def test_stale_supersede_is_refused(self):
        first = self.add("projects/alpha", "Ships in May")
        self.add("projects/alpha", "Ships in June", "--alternative")
        stale = self.run_cli("add", "projects/alpha", "--source", "owner", "--recorder", "bot", "--kind",
                             "statement", "--ref", "t", "--text", "x", "--supersedes", first, "--because", "y")
        self.assertIn("Live IDs changed", stale.stderr)

    def test_alternative_creates_conflict(self):
        self.add("projects/alpha", "Ships in May")
        self.add("projects/alpha", "Ships in June", "--alternative")
        self.assertIn("conflict  projects/alpha", self.run_ok("review"))
        self.assertIn("CONFLICT", self.run_ok("context", "projects"))
        self.assertIn("alpha [conflict]", self.run_ok("context"))

    def test_review_flag(self):
        self.add("projects/shed", "Building a shed", "--review", "Permit needed?")
        self.assertIn("review    projects/shed", self.run_ok("review"))
        self.assertIn("shed [review]", self.run_ok("context"))

    def test_retire_hides_topic_but_keeps_history(self):
        self.add("career/role", "Product manager since 2024")
        self.add("preferences/role-copy", "Product manager")
        self.run_ok("retire", "preferences/role-copy", "--into", "career/role", "--recorder", "bot",
                    "--ref", "test", "--because", "Same fact as career/role")
        self.run_ok("check")
        self.assertNotIn("role-copy", self.run_ok("list"))
        self.assertNotIn("role-copy", self.run_ok("context"))
        self.assertNotIn("role-copy", self.run_ok("search", "role"))
        self.assertIn("preferences/role-copy", self.run_ok("list", "--include-retired"))
        self.assertIn("retired, folded into career/role", self.run_ok("read", "preferences/role-copy"))
        self.assertIn("Product manager", self.run_ok("read", "preferences/role-copy", "--history"))
        again = self.run_cli("retire", "preferences/role-copy", "--recorder", "bot", "--ref", "t", "--because", "x")
        self.assertNotEqual(again.returncode, 0)
        missing = self.run_cli("retire", "career/role", "--into", "career/nowhere", "--recorder", "bot",
                               "--ref", "t", "--because", "x")
        self.assertNotEqual(missing.returncode, 0)

    def test_friendly_errors(self):
        self.add("projects/garden-shed", "Cedar cladding")
        self.assertIn("Did you mean: projects/garden-shed", self.run_cli("read", "projects/garden-shd").stderr)
        bad = self.run_cli("add", "garden", "--source", "owner", "--recorder", "bot", "--kind", "statement",
                           "--ref", "t", "--text", "x")
        self.assertIn("category/key", bad.stderr)
        stranger = self.run_cli("add", "projects/x", "--source", "nobody", "--recorder", "bot", "--kind",
                                "statement", "--ref", "t", "--text", "x")
        self.assertIn("Unregistered source", stranger.stderr)
        doc = self.run_ok("register", "export", "--type", "document", "--name", "An export")
        self.assertIn("actors/export.json", doc)
        by_doc = self.run_cli("add", "projects/x", "--source", "owner", "--recorder", "export", "--kind",
                              "import", "--ref", "t", "--text", "x")
        self.assertIn("document cannot record", by_doc.stderr)
        too_long = self.run_cli("add", "career/other", "--source", "owner", "--recorder", "bot", "--kind",
                                "statement", "--ref", "t", "--text", "x", "--summary", "y" * 81)
        self.assertNotEqual(too_long.returncode, 0)

    def test_check_detects_tampering(self):
        self.add("career/role", "Product manager")
        path = next((self.root / "memories" / "career").glob("*.md"))
        head, _, body = path.read_text().partition("\n---\n")
        meta = json.loads(head[4:])
        meta["recorder"] = "nobody"
        path.write_text("---\n" + json.dumps(meta) + "\n---\n" + body)
        self.assertIn("Unregistered recorder", self.run_cli("check").stderr)

    def test_moved_file_is_detected(self):
        self.add("career/role", "Product manager")
        path = next((self.root / "memories" / "career").glob("*.md"))
        (self.root / "memories" / "projects").mkdir()
        path.rename(self.root / "memories" / "projects" / path.name)
        self.assertIn("Path mismatch", self.run_cli("check").stderr)


class Reading(StoreCase):
    def test_context_and_search_skip_sensitive(self):
        self.add("instructions/tone", "Be direct")
        self.add("identity/health", "Private detail about a knee injury from running")
        self.add("preferences/sport", "Enjoys running")
        brief = self.run_ok("context")
        self.assertIn("Be direct", brief)
        self.assertNotIn("knee", brief)
        self.assertIn("identity: 1 sensitive topics", brief)
        hits = self.run_ok("search", "RUNNING")
        self.assertIn("preferences/sport", hits)
        self.assertNotIn("identity/health", hits)
        self.assertIn("identity/health", self.run_ok("search", "running", "--category", "identity"))
        self.assertNotIn("identity", self.run_ok("recall", "knee injury running"))

    def test_search_ranks_key_matches_first(self):
        self.add("projects/house-move", "Moving in spring")
        self.add("projects/job-search", "Active since November")
        self.add("career/job-search-alerts", "Two saved alerts")
        self.add("preferences/reading", "Likes to search for a good job description")
        hits = self.run_ok("search", "house move")
        self.assertEqual(hits.splitlines()[0].split()[0], "projects/house-move")
        for query in (["job search"], ["job-search"], ["job_search"], ["job", "search"]):
            hits = self.run_ok("search", *query)
            ranked = [line.split()[0] for line in hits.splitlines() if "/" in line.split()[0]]
            self.assertEqual(set(ranked[:2]), {"projects/job-search", "career/job-search-alerts"}, query)
            self.assertEqual(ranked[-1], "preferences/reading", "key matches outrank text-only matches")
        self.assertIn("retry with single words", self.run_ok("search", "zebra"))

    def test_accents_aliases_and_summary_are_searchable(self):
        self.add("preferences/coffee", "Café crème every morning", "--alias", "espresso bar")
        self.add("projects/side-gig", "Long text", "--summary", "Weekend pottery stall")
        self.assertIn("preferences/coffee", self.run_ok("search", "cafe"))
        self.assertIn("preferences/coffee", self.run_ok("search", "creme"))
        self.assertIn("preferences/coffee", self.run_ok("search", "espresso"))
        self.assertIn("projects/side-gig", self.run_ok("search", "pottery"))

    def test_context_index_lists_other_topics(self):
        self.add("instructions/tone", "Be direct")
        self.add("projects/garden-shed", "Building a cedar shed. Started in 2026.")
        self.add("career/role", "Long text", "--summary", "Current job and title")
        brief = self.run_ok("context")
        self.assertIn("- garden-shed: Building a cedar shed", brief)
        self.assertNotIn("Started", brief)
        self.assertIn("- role: Current job and title", brief)
        self.assertNotIn("Index of other topics", self.run_ok("context", "--no-index"))
        self.assertIn("- tone: Be direct", self.run_ok("context", "projects", "career"))

    def test_recall_prints_clear_matches_or_nothing(self):
        self.add("preferences/meeting-times", "No meetings on Friday afternoons")
        self.add("preferences/coffee", "Oat-milk flat white")
        out = self.run_ok("recall", "--stdin-json",
                          stdin=json.dumps({"prompt": "Book a meeting on Friday at 4pm"}))
        self.assertIn("preferences/meeting-times", out)
        self.assertNotIn("coffee", out)
        self.assertEqual(self.run_ok("recall", "what is the capital of Peru"), "")
        self.assertEqual(self.run_ok("recall", "--stdin-json", stdin="not json"), "")


class Wrapper(unittest.TestCase):
    def test_symlinked_skill_finds_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "personal-memory"
            link.symlink_to(WRAPPER.parent.parent)
            env = {k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")}
            out = subprocess.run([str(link / "scripts" / "mem"), "root"], capture_output=True,
                                 text=True, cwd=tmp, env=env)
            self.assertEqual(out.stdout.strip(), str(REPO), out.stderr)

    def test_home_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict({k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")}, MEMORY_HOME=tmp)
            missing = subprocess.run([str(WRAPPER), "root"], capture_output=True, text=True, env=env)
            self.assertIn("MEMORY_HOME", missing.stderr)
            shutil.copy(REPO / "memory.py", Path(tmp) / "memory.py")
            found = subprocess.run([str(WRAPPER), "root"], capture_output=True, text=True, env=env)
            self.assertEqual(Path(found.stdout.strip()).resolve(), Path(tmp).resolve())


class ShippedStores(unittest.TestCase):
    def run_store(self, store, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("MEMORY_")}
        if store:
            env["MEMORY_STORE"] = str(store)
        return subprocess.run([sys.executable, str(REPO / "memory.py"), *args], capture_output=True,
                              text=True, env=env)

    def test_template_store_is_valid(self):
        out = self.run_store(None, "check")
        self.assertEqual(out.returncode, 0, out.stderr)

    def test_demo_store_is_valid_and_shows_every_state(self):
        demo = REPO / "examples" / "demo"
        self.assertEqual(self.run_store(demo, "check").returncode, 0)
        review = self.run_store(demo, "review").stdout
        self.assertIn("conflict", review)
        self.assertIn("review", review)
        self.assertIn("retired", self.run_store(demo, "list", "--include-retired").stdout)
        self.assertIn("superseded", self.run_store(demo, "read", "preferences/meeting-times", "--history").stdout)


if __name__ == "__main__":
    unittest.main()
