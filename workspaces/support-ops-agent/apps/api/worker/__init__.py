# worker package shim — allows `from worker.agent_worker import run_agent`
# when apps/worker is on PYTHONPATH (or via this package from apps/api).
from pathlib import Path
import sys

# Add apps/worker to sys.path so imports work
_worker_dir = Path(__file__).resolve().parent.parent.parent / "worker"
if str(_worker_dir) not in sys.path:
    sys.path.insert(0, str(_worker_dir))
