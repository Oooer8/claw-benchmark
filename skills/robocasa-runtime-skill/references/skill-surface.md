# Skill Surface

## Purpose

Expose a stable, agent-friendly contract above raw runtime HTTP routes.

## Core discovery skills

- `list_runtime_catalog`
- `describe_runtime_environment`

## Core control skills

- `open_runtime_session`
- `get_runtime_status`
- `inspect_action_schema`
- `step_runtime_action`
- `reset_runtime_episode`
- `close_runtime_session`

## Core perception skills

- `inspect_runtime_observables`
- `read_runtime_observation`
- `render_runtime_camera`
- `read_runtime_state_snapshot`

## Recommended sets

- `catalog_agent`: discovery only
- `minimal_control_agent`: basic control loop
- `state_agent`: low-dimensional or mixed-state agents
- `vision_agent`: on-demand rendering rather than image-heavy observations
- `debug_agent`: viewer control and diagnosis

For local viewer requests, `debug_agent` should verify actual viewer liveness rather than only trusting runtime flags.

## Design rule

When a new external-agent workflow repeatedly combines multiple raw endpoints, prefer adding or refining an agent-facing skill rather than forcing agents to rediscover lifecycle semantics from route names.
