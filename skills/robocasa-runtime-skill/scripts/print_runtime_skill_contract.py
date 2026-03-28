#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


def _workspace_root() -> Path:
    return Path(__file__).resolve().parents[3]


def main() -> int:
    workspace_root = _workspace_root()
    runtime_repo = workspace_root / "robocasa_runtime"
    if runtime_repo.is_dir():
        sys.path.insert(0, str(runtime_repo))

    try:
        from robocasa_runtime.runtime_skills import list_runtime_skills
    except Exception as exc:
        print(f"Failed to import robocasa_runtime.runtime_skills: {exc}", file=sys.stderr)
        return 1

    payload = list_runtime_skills()
    summary = {
        "skill_api_version": payload["skill_api_version"],
        "recommended_skill_sets": payload["recommended_skill_sets"],
        "lifecycle_phases": payload["lifecycle_contract"]["lifecycle_phases"],
        "num_skills": len(payload["skills"]),
        "skill_names": [skill["name"] for skill in payload["skills"]],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
