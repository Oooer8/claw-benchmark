from pathlib import Path
import sys


def ensure_workspace_repo_imports() -> None:
    # Support the common local layout:
    #   clawbenchmark/
    #     robocasa/
    #     robosuite/
    #     robocasa_runtime/
    workspace_root = Path(__file__).resolve().parents[2]
    for repo_name in ("robocasa", "robosuite"):
        repo_root = workspace_root / repo_name
        if repo_root.is_dir():
            repo_root_str = str(repo_root)
            if repo_root_str not in sys.path:
                sys.path.insert(0, repo_root_str)
