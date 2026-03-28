# Codebase Map

## Goal

Use this reference when the request says to analyze "all code" related to the simulation suite.

## Top-level ownership

- `robocasa_runtime/`
  Runtime service, HTTP transport, runtime lifecycle manager, agent-facing runtime skills, runtime docs, demo and client scripts.
- `robocasa/`
  Task definitions, kitchen environment behavior, object and scene registries, task success logic, RoboCasa docs.
- `robosuite/`
  Lower-level environment lifecycle, robot control, controller composition, rendering, observables, MuJoCo integration.

## Read order

1. `robocasa_runtime/robocasa_runtime/runtime_api.py`
2. `robocasa_runtime/robocasa_runtime/runtime_skills.py`
3. `robocasa_runtime/robocasa_runtime/scripts/runtime_api_server.py`
4. `robocasa_runtime/robocasa_runtime/scripts/runtime_api_client.py`
5. `robocasa_runtime/docs/use_cases/runtime_api.md`
6. `robocasa_runtime/docs/use_cases/agent_skills.md`
7. `robocasa/robocasa/environments/kitchen/kitchen.py`
8. `robosuite/robosuite/environments/base.py`
9. `robosuite/robosuite/robots/robot.py`

## What each layer owns

### `robocasa_runtime`

- server process lifetime
- one active environment session
- open / reset / step / close orchestration
- JSON serialization of observations, state, and render outputs
- machine-readable runtime skill registry
- runtime-facing documentation

### `robocasa`

- registered kitchen tasks
- task-specific reward and success logic
- scene, object, layout, and style sampling
- kitchen-specific environment behavior layered on robosuite

### `robosuite`

- base environment reset and step loop
- renderer and viewer setup
- observable update and observation assembly
- robot action-vector composition
- controller infrastructure

## Architectural rule

When adding support for external agents:

- extend `robocasa_runtime` if the change is about lifecycle, transport, or runtime skill contracts
- extend a future adapter outside `robocasa_runtime` if the change is about a specific agent framework
- extend `robocasa` or `robosuite` only if the simulation semantics themselves are wrong or missing
