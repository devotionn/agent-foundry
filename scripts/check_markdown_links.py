"""Check repository-local Markdown links without network access.

The checker ignores fenced and inline code so examples such as ``mapping[key](arg)``
are not mistaken for Markdown links. External URLs and same-page anchors are out of
scope; the course CI verifies only paths that must exist in this checkout.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
SEARCH_ROOTS = (ROOT / "README.md", ROOT / "docs", ROOT / "labs", ROOT / "tests")
LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
EXTERNAL_RE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)


def markdown_files() -> list[Path]:
    files: list[Path] = []
    for root in SEARCH_ROOTS:
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            files.extend(root.rglob("*.md"))
    return sorted(files)


def visible_markdown_lines(path: Path):
    in_fence = False
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        logical = line.lstrip()
        while logical.startswith(">"):
            logical = logical[1:].lstrip()
        if logical.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield number, INLINE_CODE_RE.sub("", line)


def target_path(raw_target: str) -> str:
    target = raw_target.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")]
    else:
        target = target.split(maxsplit=1)[0]
    return unquote(target.split("#", 1)[0])


def main() -> int:
    failures: list[str] = []
    for markdown in markdown_files():
        for line_number, line in visible_markdown_lines(markdown):
            for match in LINK_RE.finditer(line):
                raw_target = match.group(1)
                if EXTERNAL_RE.match(raw_target.strip()):
                    continue
                local_target = target_path(raw_target)
                if not local_target:
                    continue
                if Path(local_target).is_absolute():
                    failures.append(f"{markdown.relative_to(ROOT)}:{line_number}: absolute local link: {raw_target}")
                    continue
                candidate = (markdown.parent / local_target).resolve()
                if not candidate.exists():
                    failures.append(f"{markdown.relative_to(ROOT)}:{line_number}: missing: {raw_target}")

    if failures:
        print("Broken local Markdown links:")
        print("\n".join(f"- {failure}" for failure in failures))
        return 1
    print(f"Markdown links OK ({len(markdown_files())} files checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
