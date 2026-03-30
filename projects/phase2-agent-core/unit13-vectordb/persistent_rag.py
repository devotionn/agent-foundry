"""
persistent_rag.py - Unit 13 / Two-track demo entry point
=========================================================

Teaching tracks:
  Track A (offline, default): source manifest + diff + rebuild decision
  Track B (optional):  full ChromaDB persistence flow (requires: pip install chromadb)

Design principles:
  - All manifest / diff / rebuild logic lives in unit13_shared.py
    This file is only responsible for demo orchestration (load -> call -> print).
  - chromadb is imported lazily (not at import-time).
    Track A works without chromadb installed.
  - VocabEmbedder stays in this file because it is a ChromaDB teaching companion:
    "how to turn text into a fixed-length float vector that ChromaDB can store"
    is itself a key concept in Track B.  Track A's manifest logic does not need it.

Run:
  python projects/phase2-agent-core/unit13-vectordb/persistent_rag.py
"""

from __future__ import annotations

import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

UNIT13_DIR = Path(__file__).parent
PHASE2_ROOT = UNIT13_DIR.parent
for _p in (str(UNIT13_DIR), str(PHASE2_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from shared.data_utils import content_digest  # noqa: E402

# Import all manifest-related pure logic from unit13_shared
from unit13_shared import (  # noqa: E402
    ChunkRecord,
    ManifestDiff,
    build_source_manifest,
    chunk_records_to_chroma_args,
    describe_diff,
    diff_manifests,
    docs_to_chunk_records,
    load_manifest_cases,
    load_unit13_source_documents,
    needs_rebuild,
    render_manifest_diff_preview,
    validate_manifest_cases,
    validate_source_documents,
)

DATA_DIR = UNIT13_DIR / "data"

# =============================================================================
# Backward-compat wrappers (test files and old code import these names directly)
# =============================================================================


def load_source_documents(directory=None):
    """Backward-compat: load source_docs, return list[dict]."""
    return load_unit13_source_documents(directory)


# =============================================================================
# VocabEmbedder - offline vocabulary-frequency vectorizer for ChromaDB demos
#
# Teaching context (important):
#   VocabEmbedder converts text to a fixed-length float vector so ChromaDB
#   can store it.  This is NOT a semantic vector - it is term-frequency
#   statistics, identical in nature to Unit 12's LocalEmbeddings.
#   It lives here rather than in unit13_shared because it only makes sense
#   in Track B (ChromaDB persistence) - Track A's manifest logic needs none of it.
#
# Difference from LocalEmbeddings:
#   LocalEmbeddings  -> returns Counter (sparse, variable-length) for in-memory search
#   VocabEmbedder    -> returns list[float] (dense, fixed-length) for ChromaDB storage
#
# Production replacement:
#   Swap VocabEmbedder for SentenceTransformer("BAAI/bge-small-zh-v1.5")
#   or OpenAIEmbeddings / DashScopeEmbeddings - the interface stays the same.
# =============================================================================

_MAX_VOCAB = 256


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[\w\u4e00-\u9fff]+", text.lower())


class VocabEmbedder:
    """
    Build a fixed vocabulary from a corpus, encode any text as a normalised
    term-frequency vector.

    Returns list[float] (dense, fixed-length), suitable for ChromaDB storage.
    This is a teaching stand-in and has no semantic understanding ability.
    Do not use in production environments.
    """

    def __init__(self, corpus_texts: list[str], max_vocab: int = _MAX_VOCAB) -> None:
        all_tokens: list[str] = []
        for text in corpus_texts:
            all_tokens.extend(_tokenize(text))
        top_tokens = [tok for tok, _ in Counter(all_tokens).most_common(max_vocab)]
        self._vocab: dict[str, int] = {tok: i for i, tok in enumerate(top_tokens)}
        self.dim: int = max(1, len(self._vocab))

    def encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        counter = Counter(_tokenize(text))
        norm = math.sqrt(sum(v * v for v in counter.values())) or 1.0
        for tok, count in counter.items():
            idx = self._vocab.get(tok)
            if idx is not None:
                vec[idx] = count / norm
        return vec

    def encode_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.encode(t) for t in texts]


# =============================================================================
# ChromaDB persistence helpers
# =============================================================================


def build_chroma_collection(
    persist_dir,
    documents: list[dict],
    collection_name: str = "rag_chunks",
    *,
    reset: bool = False,
):
    """
    Chunk documents and write them to a ChromaDB persistent collection.
    Returns (collection, embedder).

    persist_dir     : filesystem path
    documents       : document list from load_source_documents()
    collection_name : ChromaDB collection name
    reset           : if True, delete existing collection first
    """
    import chromadb  # lazy import - only needed for Track B

    records: list[ChunkRecord] = docs_to_chunk_records(documents)
    texts = [r.content for r in records]
    embedder = VocabEmbedder(texts)

    client = chromadb.PersistentClient(path=str(persist_dir))
    if reset:
        try:
            client.delete_collection(collection_name)
        except Exception:
            pass

    collection = client.get_or_create_collection(name=collection_name)
    chroma_args = chunk_records_to_chroma_args(records)
    embeddings = embedder.encode_batch(texts)
    collection.upsert(
        ids=chroma_args["ids"],
        documents=chroma_args["documents"],
        embeddings=embeddings,
        metadatas=chroma_args["metadatas"],
    )
    return collection, embedder


def query_chroma_collection(
    collection,
    embedder: "VocabEmbedder",
    query: str,
    top_k: int = 3,
) -> list[dict]:
    """Vector search on a loaded collection, return Top-K results."""
    query_vec = embedder.encode(query)
    result = collection.query(
        query_embeddings=[query_vec],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
    )
    hits: list[dict] = []
    for doc, meta, dist in zip(
        result["documents"][0],
        result["metadatas"][0],
        result["distances"][0],
    ):
        hits.append({
            "content": doc,
            "source": meta.get("source", ""),
            "doc_id": meta.get("doc_id", ""),
            "chunk_index": meta.get("chunk_index", 0),
            "distance": round(dist, 4),
        })
    return hits


# =============================================================================
# Demo entry points
# =============================================================================


def run_manifest_demo() -> None:
    """
    Track A (offline default): manifest build + diff + rebuild decision.

    Demonstrates four scenarios: first build / no change / content modified / new doc.
    """
    docs = load_source_documents()
    validate_source_documents(docs)
    current = build_source_manifest(docs)

    print("=" * 52)
    print("Unit 13 / Track A -- Manifest & Incremental Change Detection")
    print("=" * 52)
    print(f"\n  source_docs: {len(docs)} documents")
    for name, digest in current.items():
        print(f"    {name}: {digest[:16]}...")

    # Scenario 1: first build
    lines = render_manifest_diff_preview("Scenario 1: First build (no previous manifest)", {}, current)
    for line in lines:
        print(line)

    # Scenario 2: no change
    lines = render_manifest_diff_preview("Scenario 2: No change (re-run)", current, current)
    for line in lines:
        print(line)
    print("  [!] No changes -> skip rebuild, save time and resources")

    # Scenario 3: one document modified
    modified = dict(current)
    first_key = next(iter(modified))
    modified[first_key] = content_digest(current[first_key] + "[modified]")
    lines = render_manifest_diff_preview(
        f"Scenario 3: {first_key} content modified", current, modified
    )
    for line in lines:
        print(line)

    # Scenario 4: new document added
    extended = dict(current)
    extended["new-doc.md"] = content_digest("New document content example")
    lines = render_manifest_diff_preview("Scenario 4: New document added", current, extended)
    for line in lines:
        print(line)

    # Scenario 5: validate manifest_cases.json
    print("\n  -- manifest_cases.json validation --")
    cases = load_manifest_cases()
    validate_manifest_cases(cases)
    pass_count = 0
    for case in cases:
        diff = diff_manifests(case["previous"], case["current"])
        rebuild = needs_rebuild(diff)
        expected = case["expected_needs_rebuild"]
        match = rebuild == expected
        if match:
            pass_count += 1
        mark = "[OK]" if match else "[!!]"
        print(
            f"  {mark} [{case['case_id']}] needs_rebuild expected={expected} actual={rebuild}"
        )
    print(f"\n  Result: {pass_count}/{len(cases)} manifest cases passed")

    print("\n" + "=" * 52)
    print("Track A demo complete")


def run_chroma_demo() -> None:
    """
    Track B (optional, requires chromadb): full ChromaDB persistence flow.

    Note: VocabEmbedder is a teaching stand-in (term-frequency vectors, no semantics).
    Replace with SentenceTransformer or OpenAI/DashScope Embedding API for production.
    """
    docs = load_source_documents()
    persist_dir = Path(tempfile.mkdtemp(prefix="unit13_chroma_"))

    print()
    print("=" * 52)
    print("Unit 13 / Track B -- ChromaDB Full Persistence Flow")
    print(f"  Data directory: {persist_dir}")
    print("=" * 52)

    # Step 1: First build
    print("\n[Step 1] First build: chunk + vectorize + write to ChromaDB")
    collection, embedder = build_chroma_collection(persist_dir, docs, reset=True)
    count_after_build = collection.count()
    print(f"  Documents: {len(docs)}  Chunks: {count_after_build}")
    print(f"  Vector dim: {embedder.dim}  (VocabEmbedder vocabulary size)")
    print("  => Data written to disk, survives process restart")

    # Step 2: Reload, verify persistence
    print("\n[Step 2] Reload (simulate process restart)")
    import chromadb as _chromadb  # noqa: PLC0415

    client2 = _chromadb.PersistentClient(path=str(persist_dir))
    collection2 = client2.get_collection("rag_chunks")
    count_after_reload = collection2.count()
    print(f"  Chunks after reload: {count_after_reload}")
    assert count_after_reload == count_after_build, "Persistence failed: count mismatch"
    print("  => Data intact, persistence verified")

    # Step 3: Vector search
    print("\n[Step 3] Search demo (Top-3)")
    for q in ["How to use ChromaDB persistence", "Difference between FAISS and vector database"]:
        hits = query_chroma_collection(collection2, embedder, q, top_k=3)
        print(f"\n  Q: {q}")
        for rank, hit in enumerate(hits, 1):
            snippet = hit["content"][:50].replace("\n", " ")
            print(
                f"  #{rank} [{hit['source']}#chunk{hit['chunk_index']}]"
                f" dist={hit['distance']}  '{snippet}...'",
            )

    # Step 4: Incremental upsert
    print("\n[Step 4] Incremental upsert (add doc without rebuilding entire index)")
    new_text = (
        "VectorDB stores and retrieves high-dimensional embedding vectors. "
        "Options: ChromaDB (lightweight persistence), Faiss (large-scale in-memory), "
        "Qdrant (with filtering). Selection: small-scale use Chroma, speed use Faiss, "
        "complex filtering use Qdrant."
    )
    new_doc = {"id": "vectordb-guide", "source": "vectordb-guide.md", "content": new_text}
    new_records = docs_to_chunk_records([new_doc])
    new_texts = [r.content for r in new_records]
    new_args = chunk_records_to_chroma_args(new_records)
    new_vecs = embedder.encode_batch(new_texts)
    collection2.upsert(
        ids=new_args["ids"],
        documents=new_args["documents"],
        embeddings=new_vecs,
        metadatas=new_args["metadatas"],
    )
    count_after_upsert = collection2.count()
    print(
        f"  After adding {len(new_records)} chunk(s), total chunks: "
        f"{count_after_build} -> {count_after_upsert}"
    )
    new_hits = query_chroma_collection(collection2, embedder, "VectorDB selection advice", top_k=2)
    if new_hits:
        print(f"  Search 'VectorDB selection advice' Top-1: {new_hits[0]['source']}")
    print("  => After incremental upsert, new content immediately searchable")

    # Step 5: Metadata filter
    print("\n[Step 5] Metadata where-filter (search specific source only)")
    existing_meta = collection2.get(include=["metadatas"])["metadatas"]
    existing_sources = sorted({m.get("source", "") for m in existing_meta})
    filter_source = existing_sources[0] if existing_sources else "chroma-engineering.md"
    where_filter = {"source": {"$eq": filter_source}}
    filtered = collection2.query(
        query_embeddings=[embedder.encode("ChromaDB engineering")],
        n_results=min(3, collection2.count()),
        where=where_filter,
        include=["documents", "metadatas"],
    )
    filtered_docs = filtered["documents"][0]
    print(f"  Filter source: {filter_source}")
    print(f"  Matched {len(filtered_docs)} chunk(s)")
    for meta in filtered["metadatas"][0]:
        print(f"    source={meta['source']}  chunk_index={meta['chunk_index']}")
    print("  => where-filter enables RAG 'search specific source only' use cases")

    # Cleanup
    shutil.rmtree(persist_dir, ignore_errors=True)
    print(f"\n  [Cleanup] Removed temp dir {persist_dir}")

    print("\n" + "=" * 52)
    print("Track B demo complete")
    print("=" * 52)
    print("\nProduction upgrade notes:")
    print("  1. Replace VocabEmbedder -> SentenceTransformer / DashScopeEmbeddings")
    print("  2. Use a fixed persist_dir (not tempfile) for real persistence")
    print("  3. Persist the manifest to JSON, load on startup to decide upsert")
    print("  4. Multi-user: one collection_name per user for isolation")


def run_demo() -> None:
    run_manifest_demo()
    print()
    try:
        import chromadb  # noqa: F401
        run_chroma_demo()
    except ImportError:
        print("[Note] chromadb not installed, skipping Track B (ChromaDB persistence demo).")
        print("  Install: pip install chromadb")
        print("  Track A (manifest change detection) demonstrated fully without chromadb.")


if __name__ == "__main__":
    run_demo()
