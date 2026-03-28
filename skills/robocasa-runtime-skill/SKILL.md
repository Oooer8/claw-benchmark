---
name: robocasa-runtime-skill
description: Guide Codex to analyze, extend, document, and safely integrate RoboCasa Runtime as a long-lived robot simulation backend. Use when working with `robocasa_runtime`, designing or modifying session / episode lifecycle behavior, exposing agent-facing runtime skills, documenting observation-control contracts, or planning external agent integrations without coupling a specific agent framework into the runtime core.
---

# RoboCasa Runtime Skill

## Overview

Treat `robocasa_runtime` as the lifecycle and contract layer between external agents and RoboCasa / robosuite. Use this skill to analyze the full simulation stack, keep runtime changes centered on session / episode management and control-perception APIs, and expose agent-facing runtime skills without coupling a specific agent framework into the runtime core.

## Execution Environment

Before running RoboCasa or `robocasa_runtime`, prefer an existing project-specific Conda environment over the current shell's default Python. In this workspace, check whether the `robocasa` Conda environment exists and use it first.

- Verify the interpreter before doing any package installs:
  `conda run --no-capture-output -n robocasa python - <<'PY'`
  `import sys, numpy, mujoco`
  `print(sys.executable)`
  `print(numpy.__version__)`
  `print(mujoco.__version__)`
  `PY`
- Prefer `conda run --no-capture-output -n robocasa ...` for runtime server, demo, and validation commands when that environment is available.
- When invoking workspace code directly, prefer exporting:
  `PYTHONPATH=/home/superpku/clawbenchmark/robocasa:/home/superpku/clawbenchmark/robosuite:/home/superpku/clawbenchmark/robocasa_runtime${PYTHONPATH:+:$PYTHONPATH}`
  before `conda run ...`. This avoids accidentally importing a namespace package or site-packages stub instead of the local repos.
- Treat version guards in `robocasa/__init__.py` as authoritative. In particular, if RoboCasa asserts pinned versions such as `numpy==2.2.5` or `mujoco==3.3.1`, switch to the matching project environment before attempting ad hoc installs.
- Do not install missing packages into `base` just to get unstuck if a dedicated RoboCasa environment already exists, unless the user explicitly asks you to repair the wrong environment.

## Workflow

1. Confirm the execution environment first.
If a `robocasa` Conda environment exists, use it for all RoboCasa / runtime commands before changing code or installing dependencies.

2. Inspect runtime entry points first.
Read `robocasa_runtime/robocasa_runtime/runtime_api.py`, `runtime_skills.py`, and `scripts/runtime_api_server.py` before proposing changes.

3. Reconstruct the codebase stack.
Map which responsibilities live in `robocasa_runtime`, `robocasa`, and `robosuite`. Read `references/codebase-map.md` before making architectural claims.

4. Reconstruct the lifecycle model.
Confirm where `open`, `reset`, `step`, `close`, `success`, `done`, and `auto reset` semantics are actually implemented. Do not infer lifecycle from docs alone.

5. Separate runtime-core work from adapter work.
Put persistent simulation lifecycle, observation/control transport, and machine-readable skill contracts inside `robocasa_runtime`. Keep OpenClaw or any other agent-specific planner, memory, prompting, or tool-router code outside the runtime package unless the user explicitly requests a framework-specific adapter.

6. Inventory what already exists before adding abstractions.
Read `references/current-runtime-status.md` to compare the requested design against the current implementation, then fill gaps conservatively.

7. Prefer agent-facing skills over raw endpoint sprawl.
When adding new agent capabilities, first ask whether the addition should be represented as a stable skill with clear lifecycle semantics rather than only as another `/api/*` route.

8. Update documentation whenever contracts change.
Synchronize `robocasa_runtime/README.md`, `docs/use_cases/runtime_api.md`, `docs/use_cases/agent_skills.md`, and any redirect doc under `robocasa/docs/use_cases/`.

## Visualization Workflow

When the user explicitly asks to open a RoboCasa visualization window or watch the robot move:

- Only run the dedicated viewer smoke test when the request is explicitly about viewer behavior, random-motion visualization, or suspected viewer regressions.
- Do not run the viewer smoke test by default for generic runtime analysis, lifecycle work, or ordinary code changes.

1. Prefer the runtime path first.
Start or reuse `robocasa_runtime.scripts.runtime_api_server`, then open an env with `render_onscreen=true`.

2. Verify the display path before claiming success.
Check `DISPLAY`, verify X11 access, and confirm the viewer with both:
- runtime status fields such as `viewer_initialized`, `viewer_handle_created`, `viewer_active`
- desktop-level evidence such as `xwininfo -root -tree | rg "MuJoCo"`

3. If the runtime reports viewer fields but no desktop window appears, suspect execution-model issues before blaming the task.
Inspect `runtime_api_server.py`, `runtime_api.py`, and `robosuite/renderers/viewer/mjviewer_renderer.py` together.

4. For random-motion requests, prefer stepping through runtime rather than inventing a separate control path.
Use repeated `sample_random_action=true` steps so the behavior matches runtime contracts.

5. If onscreen viewer behavior remains unstable, only then fall back to a direct main-thread RoboCasa / robosuite script.
When falling back, explain that this is a viewer-path diagnostic, not the preferred integration path.

Use the bundled smoke test when you want a quick end-to-end check:

```bash
conda run --no-capture-output -n robocasa python skills/robocasa-runtime-skill/scripts/viewer_smoke_test.py --start-server
```

## Viewer Troubleshooting

- Do not treat `render_onscreen=true` as proof that a real window exists.
- Distinguish viewer wrapper creation from actual viewer liveness.
- If the scene looks grayscale, verify with an RGB render or channel statistics before concluding the renderer is monochrome.
- `robot0_frontview` and `robot0_agentview_center` can look very similar; compare camera pose metadata before assuming the wrong camera was selected.

## Core Rules

- Treat one open environment instance as one session.
- Treat `reset` boundaries as episode boundaries.
- Treat `step_runtime_action` as the only operation that advances simulation.
- Distinguish `success` from `done`, especially when `ignore_done=True`.
- If auto reset exists, expose it explicitly with status signals such as `pending_auto_reset` or `auto_reset_performed`.
- Prefer `inspect_action_schema` and observable-discovery surfaces before inventing new ad hoc control prompts.
- For visual agents, prefer on-demand rendering over forcing every observation to carry large image tensors.

## Quick Start

Use this skill for requests such as:

- "Analyze all code relevant to RoboCasa Runtime and summarize the simulation stack."
- "Analyze the RoboCasa runtime lifecycle and improve session / episode handling."
- "Expose agent-facing skills for RoboCasa Runtime without implementing a specific agent framework."
- "Update runtime docs after changing observation, rendering, or control contracts."
- "Design the best boundary for plugging an external agent into RoboCasa Runtime."

Run the bundled helper to inspect the current runtime skill contract:

```bash
conda run --no-capture-output -n robocasa python skills/robocasa-runtime-skill/scripts/print_runtime_skill_contract.py
```

## Reference Map

- For repo-wide ownership and code-reading order, read `references/codebase-map.md`.
- For the current runtime implementation inventory, read `references/current-runtime-status.md`.
- For lifecycle and architecture guidance, read `references/lifecycle.md`.
- For skill-surface design and recommended skill sets, read `references/skill-surface.md`.
- For change checklists and doc sync rules, read `references/change-checklist.md`.

## File Targets

Inspect these files first when modifying runtime behavior:

- `robocasa_runtime/robocasa_runtime/runtime_api.py`
- `robocasa_runtime/robocasa_runtime/runtime_skills.py`
- `robocasa_runtime/robocasa_runtime/scripts/runtime_api_server.py`
- `robocasa_runtime/robocasa_runtime/scripts/runtime_api_client.py`
- `robocasa_runtime/docs/use_cases/runtime_api.md`
- `robocasa_runtime/docs/use_cases/agent_skills.md`

Inspect these files when verifying lower-level semantics:

- `robocasa/robocasa/environments/kitchen/kitchen.py`
- `robosuite/robosuite/environments/base.py`
- `robosuite/robosuite/robots/robot.py`

Inspect these package roots when the request says "analyze all code":

- `robocasa_runtime/`
- `robocasa/`
- `robosuite/`

## Validation

After changing the runtime or its skills:

- Run `conda run --no-capture-output -n robocasa python -m compileall robocasa_runtime/robocasa_runtime` when the `robocasa` environment exists.
- Run `conda run --no-capture-output -n robocasa python skills/robocasa-runtime-skill/scripts/print_runtime_skill_contract.py` when the `robocasa` environment exists.
- If tests exist, run the narrowest runtime-focused test or smoke check available.
- For viewer-facing changes, run a smoke check that actually opens an onscreen viewer and verify it at both runtime-status and desktop-window levels.
- Re-read the docs and ensure lifecycle language still matches the code.

## Resources

- `scripts/print_runtime_skill_contract.py`
  Print current runtime skill sets and lifecycle phases from local code.
- `scripts/viewer_smoke_test.py`
  Run a compact end-to-end viewer smoke test for `render_onscreen=true`, desktop window detection, random stepping, and optional color validation.
- `references/codebase-map.md`
  Summarize the repo structure and which layer owns which responsibility.
- `references/current-runtime-status.md`
  Summarize what the current runtime already implements and what it intentionally leaves outside.
- `references/lifecycle.md`
  Summarize the runtime lifecycle model and integration boundary.
- `references/skill-surface.md`
  Summarize recommended agent-facing skills and when to use each set.
- `references/change-checklist.md`
  Provide a concise checklist for safe runtime changes and doc updates.

Do not create extra docs beyond these resources unless the user explicitly asks for them.
