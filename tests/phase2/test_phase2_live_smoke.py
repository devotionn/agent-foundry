import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE2_ROOT = ROOT / "projects/phase2-agent-core"
RUN_PHASE2_LIVE = os.getenv("RUN_PHASE2_LIVE") == "1"
FRAMEWORKS_AVAILABLE = all(
    importlib.util.find_spec(name) is not None
    for name in ("langchain_core", "langgraph")
)
CHROMADB_AVAILABLE = importlib.util.find_spec("chromadb") is not None


def load_module(name: str, relative_path: str):
    module_path = ROOT / relative_path
    extra_paths = [module_path.parent, PHASE2_ROOT]
    inserted: list[str] = []
    try:
        for path in extra_paths:
            path_str = str(path)
            if path_str not in sys.path:
                sys.path.insert(0, path_str)
                inserted.append(path_str)
        spec = importlib.util.spec_from_file_location(name, module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for path_str in inserted:
            if path_str in sys.path:
                sys.path.remove(path_str)


@unittest.skipUnless(RUN_PHASE2_LIVE, "Set RUN_PHASE2_LIVE=1 to enable framework smoke tests.")
@unittest.skipUnless(FRAMEWORKS_AVAILABLE, "langchain_core/langgraph are not installed.")
class Phase2LiveSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.unit10 = load_module(
            "phase2_unit10_runtime",
            "projects/phase2-agent-core/unit10-langchain/langchain_runtime_demo.py",
        )
        cls.unit11 = load_module(
            "phase2_unit11_runtime",
            "projects/phase2-agent-core/unit11-langgraph/langgraph_runtime_demo.py",
        )
        cls.unit14 = load_module(
            "phase2_unit14_runtime",
            "projects/phase2-agent-core/unit14-rag-agent/langgraph_rag_runtime.py",
        )

    def test_unit10_runtime_chain(self):
        case = self.unit10.load_prompt_cases()[0]
        result = self.unit10.build_runtime_chain().invoke(case)
        self.assertIn("concept", result)
        self.assertIn("langchain_version", result)

    def test_unit11_runtime_graph(self):
        app = self.unit11.build_graph()
        result = app.invoke({"question": "现在几点了"})
        self.assertEqual(result.get("route"), "tool")
        self.assertIn("Tool path", result.get("answer", ""))

    def test_unit14_runtime_graph(self):
        app = self.unit14.build_graph()
        result = app.invoke({"question": "RAG 的标准流程包含哪些步骤"})
        self.assertEqual(result.get("route"), "tech")
        self.assertIn("answer", result)


@unittest.skipUnless(RUN_PHASE2_LIVE, "Set RUN_PHASE2_LIVE=1 to enable smoke tests.")
@unittest.skipUnless(CHROMADB_AVAILABLE, "chromadb is not installed (pip install chromadb).")
class Phase2ChromaSmokeTests(unittest.TestCase):
    """
    Optional smoke tests for Unit 13 ChromaDB persistence flow.
    Requires: RUN_PHASE2_LIVE=1 AND chromadb installed.
    """

    @classmethod
    def setUpClass(cls):
        cls.persist = load_module(
            "phase2_unit13_persist_smoke",
            "projects/phase2-agent-core/unit13-vectordb/persistent_rag.py",
        )
        cls.shared = load_module(
            "phase2_unit13_shared_smoke",
            "projects/phase2-agent-core/unit13-vectordb/unit13_shared.py",
        )
        cls.persist_dir = Path(tempfile.mkdtemp(prefix="unit13_smoke_"))
        cls.docs = cls.persist.load_source_documents()
        cls.collection, cls.embedder = cls.persist.build_chroma_collection(
            cls.persist_dir, cls.docs, reset=True
        )

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.persist_dir, ignore_errors=True)

    def test_collection_created_with_chunks(self):
        """ChromaDB collection must contain at least one chunk per document."""
        count = self.collection.count()
        self.assertGreaterEqual(count, len(self.docs))

    def test_query_returns_top_k_hits(self):
        """query_chroma_collection must return exactly top_k results."""
        hits = self.persist.query_chroma_collection(
            self.collection, self.embedder, "ChromaDB persistence", top_k=2
        )
        self.assertEqual(len(hits), 2)
        for hit in hits:
            self.assertIn("content", hit)
            self.assertIn("source", hit)
            self.assertIn("distance", hit)

    def test_persistence_survives_reload(self):
        """Data written to disk must be loadable by a fresh PersistentClient."""
        import chromadb
        client2 = chromadb.PersistentClient(path=str(self.persist_dir))
        col2 = client2.get_collection("rag_chunks")
        self.assertEqual(col2.count(), self.collection.count())

    def test_incremental_upsert_adds_chunks(self):
        """upsert of a new document must increase the chunk count."""
        before = self.collection.count()
        new_doc = {
            "id": "smoke-test-doc",
            "source": "smoke-test-doc.md",
            "content": "Smoke test document for incremental upsert. " * 5,
        }
        new_records = self.shared.docs_to_chunk_records([new_doc])
        new_args = self.shared.chunk_records_to_chroma_args(new_records)
        new_vecs = self.embedder.encode_batch([r.content for r in new_records])
        self.collection.upsert(
            ids=new_args["ids"],
            documents=new_args["documents"],
            embeddings=new_vecs,
            metadatas=new_args["metadatas"],
        )
        after = self.collection.count()
        self.assertGreater(after, before)

    def test_metadata_where_filter(self):
        """ChromaDB where-filter must restrict results to matching source."""
        first_source = self.docs[0]["source"]
        filtered = self.collection.query(
            query_embeddings=[self.embedder.encode("test")],
            n_results=min(3, self.collection.count()),
            where={"source": {"$eq": first_source}},
            include=["metadatas"],
        )
        for meta in filtered["metadatas"][0]:
            self.assertEqual(meta["source"], first_source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
