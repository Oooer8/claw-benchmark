# Change Checklist

## Before editing

- Confirm whether the task belongs in runtime core or in an external agent adapter.
- Inspect current code paths in `runtime_api.py` and `runtime_skills.py`.
- Reconstruct lifecycle from code, not only from docs.
- If the request involves an onscreen viewer, inspect `runtime_api_server.py` and `robosuite/renderers/viewer/mjviewer_renderer.py` as part of the first-pass read.

## During editing

- Preserve the distinction between session, episode, and step.
- Keep `step_runtime_action` as the only simulation-advancing skill unless the user explicitly changes the contract.
- Favor machine-readable skill metadata when adding agent-facing behavior.
- Add validation for ambiguous action or rendering inputs.
- Avoid reporting viewer success from weak signals such as object existence alone; prefer explicit runtime-state signals that track real viewer liveness.

## After editing

- Update `robocasa_runtime/README.md`.
- Update `robocasa_runtime/docs/use_cases/runtime_api.md`.
- Update `robocasa_runtime/docs/use_cases/agent_skills.md`.
- Update any redirect entry under `robocasa/docs/use_cases/` if the public entry points changed.
- Run compile or smoke checks.
- For viewer changes, verify both runtime API output and actual desktop window presence.
