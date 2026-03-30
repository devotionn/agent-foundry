"""Retrieval package — ChromaDB client + KB search helpers."""
from retrieval.client import get_client, get_collection, ingest_chunks, delete_document_chunks, reset_client
from retrieval.search import search_kb

__all__ = [
    "get_client",
    "get_collection",
    "ingest_chunks",
    "delete_document_chunks",
    "reset_client",
    "search_kb",
]
