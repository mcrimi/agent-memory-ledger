import importlib.util
import os
import unittest

from helpers import StoreCase

HASH = {"MEMORY_EMBEDDER": "hash"}


class HybridSearch(StoreCase):
    def setUp(self):
        super().setUp()
        self.add("preferences/meeting-times", "No meetings on Friday afternoons")
        self.add("projects/half-marathon", "Training for a half marathon in April")
        self.add("identity/allergies", "Allergic to peanuts")

    def test_semantic_search_with_the_stdlib_backend(self):
        out = self.run_ok("search", "--semantic", "marathons", env=HASH)
        self.assertEqual(out.splitlines()[0].split()[0], "projects/half-marathon")
        self.assertIn("hybrid", out)
        self.assertNotIn("identity/allergies", out)
        self.assertTrue((self.root / ".cache" / "embeddings" / "hash-trigram-v1.json").is_file())

    def test_cache_is_reused_and_refreshed(self):
        self.run_ok("search", "--semantic", "meetings", env=HASH)
        cache = self.root / ".cache" / "embeddings" / "hash-trigram-v1.json"
        before = cache.stat().st_mtime_ns
        self.run_ok("search", "--semantic", "meetings", env=HASH)
        self.assertEqual(before, cache.stat().st_mtime_ns, "nothing changed, nothing re-embedded")
        self.add("preferences/tea", "Green tea after lunch")
        self.run_ok("search", "--semantic", "tea", env=HASH)
        self.assertNotEqual(before, cache.stat().st_mtime_ns)

    def test_identity_only_when_named(self):
        out = self.run_ok("search", "--semantic", "peanut", "--category", "identity", env=HASH)
        self.assertIn("identity/allergies", out)

    def test_missing_dependency_falls_back_to_keywords(self):
        out = self.run_ok("search", "--semantic", "friday", env={"MEMORY_EMBEDDER": "nope"})
        self.assertIn("preferences/meeting-times", out)
        self.assertIn("Semantic search unavailable", out)

    @unittest.skipUnless(importlib.util.find_spec("fastembed") and os.environ.get("MEMORY_TEST_FASTEMBED"),
                         "set MEMORY_TEST_FASTEMBED=1 with fastembed installed to run the model test")
    def test_paraphrase_with_a_real_model(self):
        out = self.run_ok("search", "--semantic", "running", "race", "next", "spring")
        self.assertEqual(out.splitlines()[0].split()[0], "projects/half-marathon")
        out = self.run_ok("search", "--semantic", "quand", "peut-on", "se", "voir")
        self.assertEqual(out.splitlines()[0].split()[0], "preferences/meeting-times")
