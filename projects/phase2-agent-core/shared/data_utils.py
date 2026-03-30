from __future__ import annotations

import hashlib
import json
from pathlib import Path


def load_json(path: str | Path) -> list[dict[str, object]]:
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    if not isinstance(payload, list):
        raise ValueError(f"{file_path} 必须是 JSON 数组")
    return payload


def read_source_documents(directory: str | Path) -> list[dict[str, str]]:
    root = Path(directory)
    documents: list[dict[str, str]] = []
    for file_path in sorted(root.glob("*.md")):
        content = file_path.read_text(encoding="utf-8").strip()
        documents.append(
            {
                "id": file_path.stem,
                "source": file_path.name,
                "content": content,
            }
        )
    return documents


def content_digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
