from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_MODULES = ["openai", "dotenv", "rich"]
PHASE2_MODULES = ["langchain_core", "langgraph"]
VECTOR_MODULES = ["chromadb", "faiss"]


def is_venv_active() -> bool:
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def has_module(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def print_check(name: str, ok: bool, detail: str) -> None:
    status = "OK" if ok else "MISSING"
    print(f"[{status}] {name}: {detail}")


def print_module_group(title: str, modules: list[str]) -> None:
    print(f"\n{title}")
    for module_name in modules:
        installed = has_module(module_name)
        print_check(module_name, installed, "installed" if installed else "not installed")


def main() -> None:
    print("Phase 0 / Environment Check")
    print(f"Repo root: {ROOT}")
    print(f"Current working directory: {Path.cwd()}")
    print(f"Python executable: {sys.executable}")
    print(f"Python version: {sys.version.split()[0]}")
    print()

    supported_python = (3, 11) <= sys.version_info[:2] <= (3, 12)
    print_check("Python 3.11 or 3.12", supported_python, sys.version.split()[0])
    print_check("Repository root exists", ROOT.exists(), str(ROOT))
    print_check("Running from repo root", Path.cwd().resolve() == ROOT.resolve(), str(Path.cwd()))
    print_check("Virtual environment active", is_venv_active(), sys.prefix)
    print_check(".env.example exists", (ROOT / ".env.example").exists(), str(ROOT / ".env.example"))
    env_exists = (ROOT / ".env").exists()
    env_detail = str(ROOT / ".env") if env_exists else "not configured (optional Live Track only)"
    print(f"[OPTIONAL] .env: {env_detail}")

    print_module_group("Base dependencies", BASE_MODULES)
    print_module_group("Phase 2 framework dependencies", PHASE2_MODULES)
    print_module_group("Vector DB dependencies", VECTOR_MODULES)

    print("\nRecommended next step")
    if Path.cwd().resolve() != ROOT.resolve():
        print("- First run commands from the repository root.")
    elif not is_venv_active():
        print("- Activate your virtual environment before continuing.")
        print("- Windows fallback: .\\.venv-course\\Scripts\\python.exe <your_command>")
    elif not all(has_module(name) for name in BASE_MODULES):
        print("- Install base dependencies: python -m pip install -c requirements/course-constraints.txt -r requirements/base.txt")
    else:
        print("- Environment basics look good. You can start Phase 1 / Unit 1.")
        if not env_exists:
            print("- Optional later: copy .env.example to .env before a labelled live demo.")


if __name__ == "__main__":
    main()

