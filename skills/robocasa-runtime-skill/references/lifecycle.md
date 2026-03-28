# Lifecycle

## Summary

Treat `robocasa_runtime` as a long-lived simulation backend with one active environment session at a time.

## Runtime layers

- Process layer: the HTTP server stays alive until shutdown.
- Session layer: one opened environment instance persists until close or replacement.
- Episode layer: each reset starts a new rollout within the active session.
- Step layer: only `step_runtime_action` advances the simulation.

## Required semantics

- `open_runtime_session` starts the first episode immediately.
- `reset_runtime_episode` starts the next episode in the same session.
- `done` means the episode ended, not that the server stopped.
- `success` is task success and must not be conflated with `done`.
- If auto reset is supported, expose it with explicit fields such as `pending_auto_reset` and `auto_reset_performed`.

## Integration boundary

Keep these concerns inside runtime:

- session and episode lifecycle
- observation and rendering transport
- action validation and execution
- machine-readable runtime skills

Keep these concerns outside runtime unless explicitly requested:

- planner policy logic
- LLM prompting
- memory and tool routers
- OpenClaw or other framework-specific adapters
