"""
unit13_shared.py — Unit 13 向量数据库工程化 · 纯逻辑层
=======================================================

原则：
  - 没有任何 print()，没有任何 demo 逻辑
  - 不依赖 chromadb（任何 Chroma 引用都放在 persistent_rag.py 里）
  - 100% 可离线测试，无需 API Key
  - 两个 demo 脚本都 import 这里，逻辑与展示完全分离

分区：
  §1  常量 & 契约键集合
  §2  数据类（FilterCase / IndexStrategyDecision / ManifestDiff / ChunkRecord）
  §3  数据加载 & 校验（filter_cases / strategy_cases / manifest_cases / source_docs）
  §4  metadata filter 纯逻辑
  §5  索引选型决策
  §6  source manifest & diff & rebuild 判定
  §7  chunk record 构造
  §8  展示辅助（返回 list[str]，不 print）
  §9  统计
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

PHASE2_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE2_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE2_ROOT))

from shared.data_utils import content_digest, load_json, read_source_documents

DATA_DIR = Path(__file__).parent / "data"

# =============================================================================
# §1  常量 & 契约键集合
# =============================================================================

REQUIRED_FILTER_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "metadata", "filter", "expected"}
)

REQUIRED_STRATEGY_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "doc_count", "update_frequency", "expected_engine"}
)

REQUIRED_MANIFEST_CASE_KEYS: frozenset[str] = frozenset(
    {"case_id", "previous", "current", "expected_needs_rebuild"}
)

VALID_OPERATORS: frozenset[str] = frozenset({"$eq", "$in", "$gte", "$lte"})

VALID_LOGICAL_OPS: frozenset[str] = frozenset({"$and", "$or"})

VALID_UPDATE_FREQUENCIES: frozenset[str] = frozenset({"low", "medium", "high"})

# =============================================================================
# §2  数据类
# =============================================================================


@dataclass
class FilterCase:
    """一条 metadata filter 测试用例，来自 filter_cases.json。"""
    case_id: str
    metadata: dict[str, object]
    filter_expr: dict[str, object] | None
    expected: bool
    teaching_note: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, object]) -> "FilterCase":
        return cls(
            case_id=str(d["case_id"]),
            metadata=dict(d["metadata"]),         # type: ignore[arg-type]
            filter_expr=d.get("filter"),           # type: ignore[arg-type]
            expected=bool(d["expected"]),
            teaching_note=str(d.get("teaching_note", "")),
        )


@dataclass
class IndexStrategyDecision:
    """choose_index_strategy() 的返回值，带展示用字段。"""
    engine: str
    reason: str
    doc_count: int
    update_frequency: str
    persistence_notes: str = ""

    def summary(self) -> str:
        return f"{self.engine} ({self.reason})"


@dataclass
class ManifestDiff:
    """diff_manifests() 的返回值，三个变更集合。"""
    added: list[str]
    removed: list[str]
    changed: list[str]

    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.changed)

    def total_changes(self) -> int:
        return len(self.added) + len(self.removed) + len(self.changed)


@dataclass
class ChunkRecord:
    """持久化可用的切块记录，含完整来源信息。"""
    chunk_id: str           # "doc_id::chunkN"
    source: str             # 文件名，如 "chroma-engineering.md"
    doc_id: str             # 文件 stem，如 "chroma-engineering"
    chunk_index: int        # 该文档内的编号（从 0 开始）
    content: str            # 块文本内容
    char_count: int = field(init=False)

    def __post_init__(self) -> None:
        self.char_count = len(self.content)

    def content_preview(self, n: int = 60) -> str:
        return self.content[:n] + ("..." if len(self.content) > n else "")


# =============================================================================
# §3  数据加载 & 校验
# =============================================================================


def load_filter_cases(path: str | Path | None = None) -> list[dict[str, object]]:
    """加载 filter_cases.json，返回原始 dict 列表（向后兼容）。"""
    return load_json(path or DATA_DIR / "filter_cases.json")


def validate_filter_cases(cases: list[dict[str, object]]) -> None:
    """校验 filter_cases 列表；有任何不合格则抛 ValueError。"""
    if not cases:
        raise ValueError("filter_cases 不能为空")
    for i, case in enumerate(cases):
        missing = REQUIRED_FILTER_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(
                f"filter_cases[{i}] ({case.get('case_id', '?')}) 缺少字段: {missing}"
            )
        if not isinstance(case.get("expected"), bool):
            raise ValueError(
                f"filter_cases[{i}].expected 必须是 bool，得到 {type(case.get('expected'))}"
            )
        if not isinstance(case.get("metadata"), dict):
            raise ValueError(f"filter_cases[{i}].metadata 必须是 dict")


def load_strategy_cases(path: str | Path | None = None) -> list[dict[str, object]]:
    return load_json(path or DATA_DIR / "strategy_cases.json")


def validate_strategy_cases(cases: list[dict[str, object]]) -> None:
    if not cases:
        raise ValueError("strategy_cases 不能为空")
    for i, case in enumerate(cases):
        missing = REQUIRED_STRATEGY_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(
                f"strategy_cases[{i}] ({case.get('case_id', '?')}) 缺少字段: {missing}"
            )
        freq = case.get("update_frequency")
        if freq not in VALID_UPDATE_FREQUENCIES:
            raise ValueError(
                f"strategy_cases[{i}].update_frequency={freq!r} 必须是 {VALID_UPDATE_FREQUENCIES}"
            )


def load_manifest_cases(path: str | Path | None = None) -> list[dict[str, object]]:
    return load_json(path or DATA_DIR / "manifest_cases.json")


def validate_manifest_cases(cases: list[dict[str, object]]) -> None:
    if not cases:
        raise ValueError("manifest_cases 不能为空")
    for i, case in enumerate(cases):
        missing = REQUIRED_MANIFEST_CASE_KEYS - set(case.keys())
        if missing:
            raise ValueError(
                f"manifest_cases[{i}] ({case.get('case_id', '?')}) 缺少字段: {missing}"
            )
        if not isinstance(case.get("expected_needs_rebuild"), bool):
            raise ValueError(
                f"manifest_cases[{i}].expected_needs_rebuild 必须是 bool"
            )
        if not isinstance(case.get("previous"), dict):
            raise ValueError(f"manifest_cases[{i}].previous 必须是 dict")
        if not isinstance(case.get("current"), dict):
            raise ValueError(f"manifest_cases[{i}].current 必须是 dict")


def load_unit13_source_documents(
    directory: str | Path | None = None,
) -> list[dict[str, str]]:
    """加载 unit13 的 source_docs，返回 list[dict]（与 data_utils 格式一致）。"""
    return read_source_documents(directory or DATA_DIR / "source_docs")


def validate_source_documents(docs: list[dict[str, str]]) -> None:
    if not docs:
        raise ValueError("source_docs 不能为空")
    for doc in docs:
        for key in ("id", "source", "content"):
            if key not in doc:
                raise ValueError(f"source_doc 缺少字段: {key}")
        if len(doc["content"]) < 50:
            raise ValueError(
                f"source_doc {doc['source']} 内容过短（<50 字），不足以支撑检索教学"
            )


# =============================================================================
# §4  metadata filter 纯逻辑
# =============================================================================


def metadata_filter_match(
    metadata: dict[str, object],
    expr: dict[str, object] | None,
) -> bool:
    """
    判断一条 metadata record 是否满足 filter 表达式。

    支持的运算符：
      $eq   精确匹配
      $in   值在列表中
      $gte  大于等于
      $lte  小于等于
      $and  所有子表达式都为真（AND 逻辑）
      $or   任一子表达式为真（OR 逻辑）

    空表达式（None 或 {}）始终返回 True（不过滤）。
    """
    if not expr:
        return True

    # 逻辑运算符
    if "$and" in expr:
        return all(metadata_filter_match(metadata, item) for item in expr["$and"])
    if "$or" in expr:
        return any(metadata_filter_match(metadata, item) for item in expr["$or"])

    # 字段级比较
    for key, expected in expr.items():
        value = metadata.get(key)
        if isinstance(expected, dict):
            for operator, target in expected.items():
                if operator == "$eq":
                    if value != target:
                        return False
                elif operator == "$in":
                    if value not in target:
                        return False
                elif operator == "$gte":
                    if value is None or value < target:  # type: ignore[operator]
                        return False
                elif operator == "$lte":
                    if value is None or value > target:  # type: ignore[operator]
                        return False
                # 未知运算符：视为字段不匹配（宽松失败，不抛异常）
        else:
            # 简写语法：{"field": value} 等价于 {"field": {"$eq": value}}
            if value != expected:
                return False
    return True


def apply_metadata_filter(
    records: list[dict[str, object]],
    expr: dict[str, object] | None,
) -> list[dict[str, object]]:
    """批量过滤：返回所有满足 expr 的 records。"""
    return [record for record in records if metadata_filter_match(record, expr)]


def validate_filter_expression(expr: dict[str, object] | None) -> list[str]:
    """
    检查 filter 表达式的合法性，返回错误信息列表（空=合法）。
    用于教学展示和数据文件校验，不直接用于运行时过滤。
    """
    if expr is None or not expr:
        return []
    errors: list[str] = []
    # 检查逻辑运算符
    for lop in VALID_LOGICAL_OPS:
        if lop in expr:
            items = expr[lop]
            if not isinstance(items, list):
                errors.append(f"{lop} 的值必须是 list，得到 {type(items)}")
    # 检查字段级运算符
    for key, val in expr.items():
        if key in VALID_LOGICAL_OPS:
            continue
        if isinstance(val, dict):
            for op in val:
                if op not in VALID_OPERATORS:
                    errors.append(f"字段 {key!r} 使用了未知运算符 {op!r}")
    return errors


# =============================================================================
# §5  索引选型决策
# =============================================================================


def choose_index_strategy(
    doc_count: int,
    update_frequency: str,
) -> IndexStrategyDecision:
    """
    根据文档数量和更新频率给出索引引擎建议。

    规则：
      doc_count < 5,000               → InMemory/Chroma（数量小，调试优先）
      5,000 <= doc_count < 200,000    → ChromaDB（update_frequency=high）
                                         FAISS（update_frequency=low/medium）
      doc_count >= 200,000            → FAISS/HNSW 或 Milvus（大规模场景）

    注意：这是教学用的简化决策树，不是生产选型的全部依据。
    实际选型还要考虑 QPS 要求、硬件资源、运维成本等。
    """
    if doc_count < 5_000:
        return IndexStrategyDecision(
            engine="InMemory/Chroma",
            reason="数据量小（<5k），优先简单、可调试",
            doc_count=doc_count,
            update_frequency=update_frequency,
            persistence_notes="ChromaDB PersistentClient 即可覆盖",
        )
    if doc_count < 200_000:
        if update_frequency == "high":
            return IndexStrategyDecision(
                engine="ChromaDB",
                reason="需要频繁增删改查（高更新频率）和持久化",
                doc_count=doc_count,
                update_frequency=update_frequency,
                persistence_notes="upsert API 支持增量写入，无需重建",
            )
        return IndexStrategyDecision(
            engine="FAISS",
            reason="读取为主、写入少（低/中更新频率），优先检索速度",
            doc_count=doc_count,
            update_frequency=update_frequency,
            persistence_notes="定期全量重建或离线增量合并",
        )
    return IndexStrategyDecision(
        engine="FAISS/HNSW or Milvus",
        reason="大规模检索（>200k），必须工程化索引结构",
        doc_count=doc_count,
        update_frequency=update_frequency,
        persistence_notes="必须设计增量索引、分片、副本策略",
    )


# =============================================================================
# §6  source manifest & diff & rebuild 判定
# =============================================================================


def build_source_manifest(documents: list[dict[str, str]]) -> dict[str, str]:
    """
    为每篇文档生成内容哈希，构成 manifest。
    manifest 是一个 {filename: sha256_hex} 的字典。

    教学意义：
      - 哈希相同 → 内容未变，不必重建该文档的向量块
      - 哈希不同 → 内容已改，必须重新切块向量化并更新索引
    """
    return {
        doc["source"]: content_digest(doc["content"])
        for doc in documents
    }


def diff_manifests(
    previous: dict[str, str],
    current: dict[str, str],
) -> ManifestDiff:
    """
    对比前后两个 manifest，返回 ManifestDiff 对象。

    三种变化：
      added   → 新增的文档（current 有，previous 没有）
      removed → 删除的文档（previous 有，current 没有）
      changed → 内容变更的文档（两者都有，但哈希不同）
    """
    previous_keys = set(previous)
    current_keys = set(current)
    added = sorted(current_keys - previous_keys)
    removed = sorted(previous_keys - current_keys)
    changed = sorted(
        k for k in previous_keys & current_keys if previous[k] != current[k]
    )
    return ManifestDiff(added=added, removed=removed, changed=changed)


def needs_rebuild(diff: ManifestDiff | dict[str, list[str]]) -> bool:
    """
    判断是否需要重建索引。

    接受 ManifestDiff dataclass 或旧版 dict（向后兼容）。
    有任何 added / removed / changed 即返回 True。
    """
    if isinstance(diff, ManifestDiff):
        return diff.has_changes()
    # 向后兼容：dict 格式
    return any(diff.get(key) for key in ("added", "removed", "changed"))


def describe_diff(diff: ManifestDiff) -> list[str]:
    """把 ManifestDiff 转成人类可读的描述行（不 print）。"""
    lines: list[str] = []
    if not diff.has_changes():
        lines.append("  无变更，可跳过重建。")
        return lines
    if diff.added:
        lines.append(f"  新增 {len(diff.added)} 篇: {', '.join(diff.added)}")
    if diff.removed:
        lines.append(f"  删除 {len(diff.removed)} 篇: {', '.join(diff.removed)}")
    if diff.changed:
        lines.append(f"  变更 {len(diff.changed)} 篇: {', '.join(diff.changed)}")
    lines.append(f"  => needs_rebuild: True  (共 {diff.total_changes()} 项变化)")
    return lines


# =============================================================================
# §7  chunk record 构造
# =============================================================================


def _chunk_text(text: str, chunk_size: int = 200, overlap: int = 40) -> list[str]:
    """滑动窗口切块（与 Unit 12 unit12_shared.chunk_text 逻辑一致）。"""
    if not text:
        return []
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if not (0 <= overlap < chunk_size):
        raise ValueError("overlap 必须满足 0 <= overlap < chunk_size")
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - overlap
    return chunks


def docs_to_chunk_records(
    documents: list[dict[str, str]],
    chunk_size: int = 200,
    overlap: int = 40,
) -> list[ChunkRecord]:
    """
    把文档列表切块，返回 list[ChunkRecord]。

    ChunkRecord.chunk_id 格式："{doc_id}::chunk{index}"
    """
    records: list[ChunkRecord] = []
    for doc in documents:
        for idx, piece in enumerate(_chunk_text(doc["content"], chunk_size, overlap)):
            records.append(
                ChunkRecord(
                    chunk_id=f"{doc['id']}::chunk{idx}",
                    source=doc["source"],
                    doc_id=doc["id"],
                    chunk_index=idx,
                    content=piece,
                )
            )
    return records


def chunk_records_to_chroma_args(
    records: list[ChunkRecord],
) -> dict[str, list[object]]:
    """
    把 ChunkRecord 列表转成 collection.upsert() 的参数字典
    （不含 embeddings，调用方自行添加）。

    返回格式：
        {"ids": [...], "documents": [...], "metadatas": [...]}
    """
    return {
        "ids": [r.chunk_id for r in records],
        "documents": [r.content for r in records],
        "metadatas": [
            {
                "source": r.source,
                "doc_id": r.doc_id,
                "chunk_index": r.chunk_index,
            }
            for r in records
        ],
    }


# =============================================================================
# §8  展示辅助（返回 list[str]，不 print）
# =============================================================================


def render_filter_preview(
    cases: list[dict[str, object]],
    *,
    show_teaching_note: bool = False,
) -> list[str]:
    """
    把 filter cases 的运行结果渲染成可打印行。
    使用 [OK] / [!!] 代替 Unicode 符号，保证 Windows GBK 控制台兼容。
    """
    lines: list[str] = []
    for case in cases:
        matched = metadata_filter_match(
            case["metadata"],  # type: ignore[arg-type]
            case.get("filter"),  # type: ignore[arg-type]
        )
        expected = case["expected"]
        mark = "[OK]" if matched == expected else "[!!]"
        lines.append(
            f"  {mark} {case['case_id']}: filter={case.get('filter')} "
            f"-> {matched} (expected={expected})"
        )
        if show_teaching_note and case.get("teaching_note"):
            lines.append(f"      note: {case['teaching_note']}")
    return lines


def render_strategy_decision(decision: IndexStrategyDecision) -> list[str]:
    """把 IndexStrategyDecision 渲染成可打印行。"""
    return [
        f"  doc_count={decision.doc_count:<8}  update_freq={decision.update_frequency:<6}"
        f"  => {decision.engine}",
        f"     reason: {decision.reason}",
        f"     persistence: {decision.persistence_notes}",
    ]


def render_manifest_diff_preview(
    label: str,
    previous: dict[str, str],
    current: dict[str, str],
) -> list[str]:
    """渲染一个 diff 场景的摘要（标题 + diff 描述）。"""
    diff = diff_manifests(previous, current)
    rebuild = needs_rebuild(diff)
    lines: list[str] = [f"\n[{label}]"]
    lines.extend(describe_diff(diff))
    lines.append(f"  needs_rebuild -> {rebuild}")
    return lines


def render_chunk_records_summary(records: list[ChunkRecord]) -> list[str]:
    """展示切块结果摘要。"""
    lines: list[str] = [f"  总块数: {len(records)}"]
    by_doc: dict[str, int] = {}
    for r in records:
        by_doc[r.doc_id] = by_doc.get(r.doc_id, 0) + 1
    for doc_id, count in sorted(by_doc.items()):
        lines.append(f"    {doc_id}: {count} 块")
    return lines


# =============================================================================
# §9  统计
# =============================================================================


def session_stats(
    docs_loaded: int,
    filter_cases_validated: int,
    strategy_cases_validated: int,
    manifest_cases_validated: int,
) -> dict[str, object]:
    return {
        "docs_loaded": docs_loaded,
        "filter_cases_validated": filter_cases_validated,
        "strategy_cases_validated": strategy_cases_validated,
        "manifest_cases_validated": manifest_cases_validated,
        "total_cases": (
            filter_cases_validated + strategy_cases_validated + manifest_cases_validated
        ),
    }
