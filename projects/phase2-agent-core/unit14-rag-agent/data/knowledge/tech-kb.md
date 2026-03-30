# Tech KB - AI Engineering Core Concepts

## 1. RAG Standard Six-Step Pipeline
RAG (Retrieval-Augmented Generation): retrieve + generate. Core idea: retrieve
from external knowledge base at query time instead of encoding knowledge into model
parameters.

Six steps:
1. Chunking: Split long documents into short segments. chunk size affects precision.
   overlap prevents context breaks at sentence boundaries.
2. Embedding: Convert each chunk to a dense vector. LocalEmbeddings uses TF cosine.
   Production: text-embedding-3-small or similar pre-trained model.
3. Indexing: Store vectors in a vector database (FAISS/ChromaDB) for efficient
   nearest-neighbor search.
4. Retrieval: Vectorize the user question, find top-K nearest chunks. The similarity
   score drives the quality gate downstream.
5. Context Assembly: Inject retrieved chunks into Prompt, asking LLM to answer only
   based on provided content.
6. Generation: LLM reads context-enriched Prompt and generates a grounded answer.

## 2. Vector Database vs Search Engine

FAISS (search engine): only nearest-neighbor search, manual serialization, no
metadata filtering. Best for fast in-memory prototyping.

ChromaDB (vector database): search + persistence + metadata filtering + CRUD.
Auto-saves to disk, survives restarts. Suited for production or multi-restart
environments.

Vector: high-dimensional float list for semantic similarity. Two semantically
similar texts have cosine similarity >= 0.8.

## 3. LangGraph State Graph

LangGraph models workflows as DAGs: nodes are functions, edges are conditional
transitions.

Key advantages:
- Stateful: all nodes share a State TypedDict, context is preserved across steps
- Branching and loops: add_conditional_edges for dynamic routing; loop nodes for retry
- Observable: every state change can be logged or checkpointed

StateGraph minimal skeleton:
  builder = StateGraph(MyState)
  builder.add_node("answer", lambda s: {"answer": s["question"]})
  builder.set_entry_point("answer")
  builder.add_edge("answer", END)
  graph = builder.compile()

## 4. Agentic RAG Decision Layer

Agentic RAG adds three intelligence layers on top of the standard RAG pipeline:

Layer 1 - Routing (route_query):
  Analyze question keywords, decide which knowledge base to retrieve from.
  Tech keywords (RAG, LangGraph, vector, embedding) -> tech KB
  Career keywords (interview, resume, job, offer) -> career KB
  No keyword match -> direct (skip retrieval, answer directly)

Layer 2 - Quality Gate (should_retry_retrieval):
  After retrieval, judge result quality by the top similarity score.
  best_score < threshold (default 0.1) -> trigger retry
  Prevents injecting irrelevant chunks into the generation step.

Layer 3 - Next Step Decision (choose_next_step):
  Combine routing result + quality gate signal + retry count.
  4 outcomes:
    answer_directly               (route=direct)
    answer_with_tech_retrieval    (route=tech, quality OK)
    answer_with_career_retrieval  (route=career, quality OK)
    rewrite_query                 (quality bad, retries left)
    fallback_to_direct_answer     (quality bad, retries exhausted)
  fallback is the safety net: when retries exhausted, answer directly rather than crash.

## 5. Offline Evaluation

Evaluation is what distinguishes Agentic RAG from guess-based tuning.

judge_answer keyword coverage scoring:
  matched_keywords / total_keywords = score
  score >= 0.5 -> passed (covering at least half the expected keywords)
  Advantage: zero API cost, deterministic, regression-proof
  Limitation: keywords do not equal semantics; high score does not mean logically correct

run_offline_eval batch evaluation:
  Input: cases (question + expected_keywords + expected_route) + answers dict
  Output: pass_rate (keyword coverage pass rate) + route_accuracy (routing accuracy)
  The two metrics are independent: correct routing does not imply good answer.

Evaluation-driven development workflow:
  1. Write eval cases first (spec / contract)
  2. Run eval, establish baseline
  3. Modify algorithm, re-run eval, compare delta
  4. If pass_rate drops -> regression detected, investigate immediately
