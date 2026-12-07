"""Optional hybrid search: local embeddings fused with keyword ranking (Reciprocal Rank Fusion).

memory.py imports this only for `search --semantic` and `recall --semantic`. The core stays
standard-library only. Two backends:

  fastembed (default)  pip install -r requirements-semantic.txt. Runs a small ONNX model on CPU,
                       on this machine. Nothing leaves it. The model downloads once (~220 MB).
  hash                 MEMORY_EMBEDDER=hash. Character-trigram vectors, standard library only.
                       Catches typos and word forms, not meaning. Used by the tests.

Vectors are derived data. They live in .cache/embeddings/ (gitignored) with a content hash per
record, so only new or changed records are embedded again. Identity records are embedded only
when a search names --category identity.
"""
import hashlib
import json
import math
import os
import re
import unicodedata
import zlib
from pathlib import Path

DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RRF_K = 60          # Cormack et al., 2009
SEMANTIC_DEPTH = 50  # how many semantic neighbours enter the fusion
HASH_DIM = 512


class Unavailable(Exception):
    pass


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def _normalize(vector):
    norm = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / norm for x in vector]


class HashEmbedder:
    name = "hash-trigram-v1"

    def embed(self, texts):
        out = []
        for text in texts:
            vec = [0.0] * HASH_DIM
            for word in re.findall(r"[^\W_]+", _fold(text)):
                padded = f"#{word}#"
                for i in range(max(1, len(padded) - 2)):
                    vec[zlib.crc32(padded[i:i + 3].encode()) % HASH_DIM] += 1.0
            out.append(_normalize(vec))
        return out


class FastEmbedder:
    def __init__(self, model):
        try:
            from fastembed import TextEmbedding
        except ImportError:
            raise Unavailable("pip install -r requirements-semantic.txt") from None
        self.name = model
        self._model = TextEmbedding(model_name=model)

    def embed(self, texts):
        return [_normalize([float(x) for x in v]) for v in self._model.embed(list(texts))]


def embedder():
    kind = os.environ.get("MEMORY_EMBEDDER", "fastembed")
    if kind == "hash":
        return HashEmbedder()
    if kind == "fastembed":
        return FastEmbedder(os.environ.get("MEMORY_EMBED_MODEL", DEFAULT_MODEL))
    raise Unavailable(f"unknown MEMORY_EMBEDDER {kind!r}")


def document(meta, body):
    category, key = meta["topic"].split("/")
    parts = [f"{category}: {key.replace('-', ' ')}.", meta.get("summary", ""),
             " ".join(meta.get("aliases", [])), body]
    return " ".join(p for p in parts if p)


class Cache:
    def __init__(self, root, model):
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", model)
        self.path = Path(root) / ".cache" / "embeddings" / f"{safe}.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.dirty = False

    def vectors(self, docs, model):
        """docs: {record_id: text}. Embed what is missing or changed, return {record_id: vector}."""
        digests = {k: hashlib.sha256(t.encode("utf-8")).hexdigest()[:16] for k, t in docs.items()}
        todo = [k for k in docs if self.data.get(k, {}).get("h") != digests[k]]
        if todo:
            for key, vec in zip(todo, model.embed([docs[k] for k in todo])):
                self.data[key] = {"h": digests[key], "v": [round(x, 6) for x in vec]}
            self.dirty = True
        return {k: self.data[k]["v"] for k in docs}

    def save(self):
        if not self.dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data), encoding="utf-8")
        os.replace(tmp, self.path)


def semantic_ranking(store, query, categories, include_retired, root):
    """[(cosine, topic, record_id)] best first, over live records in the given categories."""
    model = embedder()
    docs, topics = {}, {}
    for topic, ids in store.visible(include_retired).items():
        if topic.split("/")[0] not in categories:
            continue
        for key in ids:
            meta, body = store.records[key]
            docs[key] = document(meta, body)
            topics[key] = topic
    if not docs:
        return []
    cache = Cache(root, model.name)
    vectors = cache.vectors(docs, model)
    cache.save()
    q = model.embed([query])[0]
    scored = [(sum(a * b for a, b in zip(q, v)), topics[k], k) for k, v in vectors.items()]
    scored.sort(key=lambda s: (-s[0], s[1]))
    return scored


def hybrid(store, query, categories, keyword_hits, include_retired, root):
    """Fuse the semantic ranking with the gated keyword hits.

    Returns [(topic, record_id, rrf_score, cosine, in_keyword)] best first."""
    semantic = semantic_ranking(store, query, categories, include_retired, root)[:SEMANTIC_DEPTH]
    scores, cosine, topic_of, in_kw = {}, {}, {}, set()
    for rank, (cos, topic, key) in enumerate(semantic, 1):
        scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
        cosine[key], topic_of[key] = cos, topic
    for rank, hit in enumerate(keyword_hits, 1):
        key = hit[3]
        scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
        topic_of[key] = hit[2]
        in_kw.add(key)
    fused = sorted(scores, key=lambda k: (-scores[k], topic_of[k]))
    return [(topic_of[k], k, scores[k], cosine.get(k, 0.0), k in in_kw) for k in fused]
