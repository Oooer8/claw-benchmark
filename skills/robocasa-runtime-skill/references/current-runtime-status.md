# Current Runtime Status

## Implemented today

- a persistent HTTP runtime server for RoboCasa environments
- a single active session at a time
- `open` starting the first episode immediately
- explicit `reset` for the next episode in the same session
- one-step control execution through `step_runtime_action`
- low-level observation reads, state snapshots, and camera rendering
- action schema discovery
- observable discovery through `inspect_runtime_observables`
- machine-readable runtime skill registry with recommended skill sets
- lifecycle status fields such as `lifecycle_phase`, `episode_step_count`, and `session_step_count`

## Implemented design stance

- treat `robocasa_runtime` as a long-lived backend
- separate runtime lifecycle from external agent logic
- prefer agent-facing skills above raw endpoint usage for external agents
- keep `success` and `done` as distinct signals

## Intentionally not implemented

- OpenClaw-specific integration
- any other concrete agent framework adapter
- multi-session orchestration
- streaming observation transport
- planner, memory, or prompting logic

## What to improve conservatively

- tighten lifecycle state reporting
- validate ambiguous action or render inputs
- improve self-describing observation and action contracts
- refine recommended skill sets for different agent types
- keep docs aligned with runtime behavior
- keep onscreen viewer diagnostics honest, especially around window liveness versus requested viewer state

## What not to do by default

- do not hardwire runtime to a single agent framework
- do not mix planner logic into the runtime core
- do not add new runtime routes when a clearer skill-layer abstraction is enough
