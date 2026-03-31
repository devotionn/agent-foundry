"""Evidence connector package.

Public surface:
    BaseConnector       — abstract interface, all connectors implement this
    EvidenceCandidate   — value object returned by search()
    ConnectorError      — typed error for connector failures
    WebSearchConnector  — mock web search (upgrade: real search API)
    FileSearchConnector — mock file/RAG search (upgrade: real vector store)
    MockConnector       — deterministic test connector
"""
from packages.connectors.base import BaseConnector, ConnectorError, EvidenceCandidate
from packages.connectors.web_search import WebSearchConnector
from packages.connectors.file_search import FileSearchConnector
from packages.connectors.mock import MockConnector

__all__ = [
    "BaseConnector",
    "ConnectorError",
    "EvidenceCandidate",
    "WebSearchConnector",
    "FileSearchConnector",
    "MockConnector",
]
