# Semantic search (optional)

**TL;DR:** `pip install -r requirements-semantic.txt`, then add `--semantic` to `mem search` or `mem recall`. A small embedding model runs on your machine, and its ranking is fused with the keyword ranking. The core CLI stays standard-library only.

## When it helps

Keyword search finds `preferences/coffee` when you search «coffee» or «café». It misses «what do I like to drink», «running race next spring» for a half-marathon project, or a question in French about records written in English. Embeddings catch those. They're weaker on rare exact terms (names, acronyms, codes), which is why the two rankings are fused rather than swapped.

In my own store of a few hundred topics, keyword search and the index already found nearly every short query. The hybrid mode fixed most of the paraphrase and cross-language misses, and lost nothing on exact terms.

## How it works

1. Each live record becomes one text: category, key words, summary, aliases and body.
2. A local model embeds those texts once. Vectors go to `.cache/embeddings/<model>.json` with a content hash per record, so later runs embed only new or changed records. The cache is gitignored and can be deleted any time.
3. The query is embedded and compared with every record (cosine similarity, brute force; at this scale it takes microseconds, so no FAISS or vector database).
4. **Reciprocal Rank Fusion** (k = 60) merges the semantic ranking with the keyword ranking. Only *strong* keyword hits enter the fusion: those that matched at least half the query words and as many as the best hit. Loose one-word matches otherwise push noise up.
5. Results below a similarity floor are dropped unless they were a keyword hit.

Identity records are embedded only when a search names `--category identity`.

## Install

```sh
python3 -m venv .venv && . .venv/bin/activate     # optional, keeps it separate
pip install -r requirements-semantic.txt          # fastembed: ONNX runtime, no PyTorch
mem search --semantic what do I like to drink     # first run downloads the model once
```

The default model is `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (about 220 MB, 50+ languages). Everything runs on CPU, locally. No text leaves your machine.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `MEMORY_EMBED_MODEL` | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Any fastembed text model. `BAAI/bge-small-en-v1.5` (about 67 MB) is a good English-only choice. |
| `MEMORY_EMBEDDER` | `fastembed` | `hash` uses character trigrams from the standard library. It catches typos and word forms, not meaning. The tests use it. |
| `MEMORY_SEARCH_MIN_SIMILARITY` | `0.30` | Floor for semantic-only results in `search`. |
| `MEMORY_RECALL_MIN_SIMILARITY` | `0.45` | Floor for `recall`, which should stay quiet unless something clearly matches. |

If fastembed isn't installed, `--semantic` prints a note and falls back to keyword results.

## Results on the demo store

From `examples/demo`, with the default model:

| Query | Top result | Keyword search alone |
|---|---|---|
| what do I like to drink | `preferences/coffee` | found (the record says «Drinks») |
| running race next spring | `projects/half-marathon` | nothing |
| quels livres aime-t-il | `preferences/books` | nothing |
| shed planning permission | `projects/garden-shed` | weak one-word hit |
| foods that make me sick, `--category identity` | `identity/allergies` | nothing |

## Cost

- About 250 MB of Python packages and 220 MB for the model.
- A cold CLI call loads the model in one to two seconds. Acceptable for a hook. If it ever matters, keep the model warm in a small local process.
- Re-embedding the whole store takes seconds. Day to day, only the sweep's new records get embedded.
