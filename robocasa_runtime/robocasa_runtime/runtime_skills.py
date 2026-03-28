from __future__ import annotations

from copy import deepcopy
from typing import Any


SKILL_API_VERSION = "1.1"

CATALOG_AGENT_SKILLS = [
    "list_runtime_catalog",
    "describe_runtime_environment",
]

MINIMAL_CONTROL_AGENT_SKILLS = [
    "open_runtime_session",
    "get_runtime_status",
    "inspect_action_schema",
    "step_runtime_action",
    "reset_runtime_episode",
    "close_runtime_session",
]

STATE_AGENT_SKILLS = [
    *CATALOG_AGENT_SKILLS,
    *MINIMAL_CONTROL_AGENT_SKILLS[:-2],
    "inspect_runtime_observables",
    "read_runtime_observation",
    "read_runtime_state_snapshot",
    "reset_runtime_episode",
    "close_runtime_session",
]

VISION_AGENT_SKILLS = [
    *CATALOG_AGENT_SKILLS,
    *MINIMAL_CONTROL_AGENT_SKILLS[:-2],
    "inspect_runtime_observables",
    "render_runtime_camera",
    "read_runtime_state_snapshot",
    "reset_runtime_episode",
    "close_runtime_session",
]

DEFAULT_AGENT_SKILLS = list(STATE_AGENT_SKILLS)

DEBUG_AGENT_SKILLS = [
    *DEFAULT_AGENT_SKILLS,
    "control_runtime_viewer",
]

_SKILLS: list[dict[str, Any]] = [
    {
        "name": "list_runtime_catalog",
        "summary": "List available environments, robots, controllers, layouts, styles, and object categories.",
        "category": "discovery",
        "requires_env": False,
        "side_effects": "none",
        "raw_api_equivalent": "GET /api/options",
        "recommended_next_skills": ["describe_runtime_environment", "open_runtime_session"],
        "output_signals": ["environments", "robots", "default_open_request"],
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "describe_runtime_environment",
        "summary": "Describe a specific RoboCasa task class, docstring, module path, and constructor signature.",
        "category": "discovery",
        "requires_env": False,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/options/env_spec",
        "recommended_after": ["list_runtime_catalog"],
        "recommended_next_skills": ["open_runtime_session"],
        "output_signals": ["env_name", "class_name", "module", "init_signature"],
        "input_schema": {
            "type": "object",
            "required": ["env_name"],
            "properties": {
                "env_name": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "open_runtime_session",
        "summary": "Open an environment, replace any previous session, and immediately start the first episode.",
        "category": "session",
        "requires_env": False,
        "side_effects": "replaces the active environment and performs an initial reset",
        "raw_api_equivalent": "POST /api/env/open",
        "recommended_after": ["list_runtime_catalog", "describe_runtime_environment"],
        "recommended_next_skills": [
            "inspect_action_schema",
            "inspect_runtime_observables",
            "get_runtime_status",
        ],
        "output_signals": [
            "session_id",
            "episode_id",
            "opened",
            "started_episode",
            "observation_summary",
        ],
        "notes": [
            "This skill starts a new session and also starts the first episode.",
            "After this call, a manual reset is optional rather than required.",
            "For visual agents, prefer use_camera_obs=false and render_runtime_camera for on-demand image pulls.",
            "render_onscreen is a local debugging option. It depends on a viewer-capable runtime process rather than the generic agent-control path.",
        ],
        "input_schema": {
            "type": "object",
            "required": ["env_name"],
            "properties": {
                "env_name": {"type": "string"},
                "robots": {"oneOf": [{"type": "string"}, {"type": "array"}]},
                "camera_names": {"oneOf": [{"type": "string"}, {"type": "array"}]},
                "camera_widths": {"oneOf": [{"type": "integer"}, {"type": "array"}]},
                "camera_heights": {"oneOf": [{"type": "integer"}, {"type": "array"}]},
                "camera_depths": {"oneOf": [{"type": "boolean"}, {"type": "array"}]},
                "render_onscreen": {"type": "boolean"},
                "viewer_camera": {"type": "string"},
                "ignore_done": {"type": "boolean"},
                "use_camera_obs": {"type": "boolean"},
                "use_object_obs": {"type": "boolean"},
                "auto_reset_on_done": {"type": "boolean"},
                "include_data": {"type": "boolean"},
                "include_observation": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
                "env_kwargs": {"type": "object"},
            },
            "additionalProperties": True,
        },
    },
    {
        "name": "get_runtime_status",
        "summary": "Read the current runtime session, episode, and lifecycle phase without stepping the environment.",
        "category": "monitoring",
        "requires_env": False,
        "side_effects": "none",
        "raw_api_equivalent": "GET /api/status",
        "recommended_next_skills": ["step_runtime_action", "reset_runtime_episode"],
        "output_signals": [
            "env_open",
            "session_id",
            "episode_id",
            "lifecycle_phase",
            "pending_auto_reset",
            "success",
            "done",
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "include_data": {"type": "boolean"},
                "include_observation": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "reset_runtime_episode",
        "summary": "Reset the currently open environment and start the next episode in the same session.",
        "category": "session",
        "requires_env": True,
        "side_effects": "resets the active environment",
        "raw_api_equivalent": "POST /api/env/reset",
        "recommended_after": ["open_runtime_session", "step_runtime_action", "get_runtime_status"],
        "recommended_next_skills": ["step_runtime_action", "read_runtime_observation"],
        "output_signals": ["session_id", "episode_id", "reset_count", "reset_reason", "observation_summary"],
        "input_schema": {
            "type": "object",
            "properties": {
                "seed": {"type": "integer"},
                "include_data": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_action_schema",
        "summary": "Return action dimensions, limits, accepted payload styles, and per-robot action partition metadata.",
        "category": "control",
        "requires_env": True,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/env/action",
        "recommended_after": ["open_runtime_session"],
        "recommended_next_skills": ["step_runtime_action"],
        "output_signals": ["env_action_dim", "env_action_limits", "accepted_payload_examples", "robots"],
        "input_schema": {
            "type": "object",
            "properties": {
                "include_data": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_runtime_observables",
        "summary": "List observable metadata together with the keys currently present in the cached observation payload.",
        "category": "perception",
        "requires_env": True,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/env/observables",
        "recommended_after": ["open_runtime_session"],
        "recommended_next_skills": ["read_runtime_observation", "render_runtime_camera"],
        "output_signals": ["observables", "current_observation_keys", "current_observation_summary"],
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "step_runtime_action",
        "summary": "Execute exactly one control step and return transition signals for the active episode.",
        "category": "control",
        "requires_env": True,
        "side_effects": "advances the environment by one step",
        "raw_api_equivalent": "POST /api/env/step",
        "recommended_after": ["inspect_action_schema"],
        "recommended_next_skills": ["get_runtime_status", "read_runtime_observation", "render_runtime_camera"],
        "output_signals": [
            "reward",
            "done",
            "success",
            "pending_auto_reset",
            "auto_reset_performed",
            "episode_id",
            "session_step_count",
            "episode_step_count",
        ],
        "notes": [
            "Exactly one of action_vector, action_dict, robot_actions, or sample_random_action should be provided.",
            "If auto_reset_on_done is enabled and the previous episode ended, this skill resets before applying the new action and reports auto_reset_performed=true.",
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "action_vector": {"type": "array"},
                "action_dict": {"type": "object"},
                "robot_actions": {"type": "object"},
                "sample_random_action": {"type": "boolean"},
                "include_data": {"type": "boolean"},
                "include_observation": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "read_runtime_observation",
        "summary": "Read the latest observation dictionary or a selected subset of keys without advancing the environment.",
        "category": "perception",
        "requires_env": True,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/env/observations",
        "recommended_after": ["open_runtime_session", "step_runtime_action", "inspect_runtime_observables"],
        "recommended_next_skills": ["step_runtime_action", "get_runtime_status"],
        "output_signals": ["keys", "observations", "summary"],
        "notes": [
            "Use refresh=true only when you need a forced observable update without stepping.",
            "For large visual payloads, combine include_data=false with summary-first inspection or use render_runtime_camera.",
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "keys": {"type": "array"},
                "refresh": {"type": "boolean"},
                "include_data": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "read_runtime_state_snapshot",
        "summary": "Read an expanded sim, scene, robot, and observable state snapshot for debugging or logging.",
        "category": "inspection",
        "requires_env": True,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/env/state",
        "recommended_after": ["open_runtime_session", "step_runtime_action"],
        "recommended_next_skills": ["get_runtime_status"],
        "output_signals": ["status", "observables", "sim", "scene", "robots"],
        "input_schema": {
            "type": "object",
            "properties": {
                "include_data": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
                "include_sim_state": {"type": "boolean"},
                "include_scene_state": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "render_runtime_camera",
        "summary": "Render RGB or RGB-D from a chosen camera without changing the environment state.",
        "category": "perception",
        "requires_env": True,
        "side_effects": "none",
        "raw_api_equivalent": "POST /api/env/render",
        "recommended_after": ["open_runtime_session", "inspect_runtime_observables"],
        "recommended_next_skills": ["step_runtime_action", "get_runtime_status"],
        "output_signals": ["camera_name", "rgb", "depth"],
        "notes": [
            "Prefer this skill over large image observations when the agent only needs images on demand.",
            "This skill validates camera names against the active environment before rendering.",
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "camera_name": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "depth": {"type": "boolean"},
                "segmentation": {"type": "boolean"},
                "include_data": {"type": "boolean"},
                "encoding": {"type": "string", "enum": ["list", "base64"]},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "control_runtime_viewer",
        "summary": "Refresh the on-screen viewer or switch its camera for local debugging.",
        "category": "debug",
        "requires_env": True,
        "side_effects": "may change the current viewer camera",
        "raw_api_equivalent": "POST /api/env/viewer/refresh and /api/env/viewer/camera",
        "recommended_after": ["open_runtime_session"],
        "output_signals": [
            "viewer_initialized",
            "viewer_handle_created",
            "viewer_active",
            "camera_id",
            "camera_name",
            "available_cameras",
        ],
        "notes": [
            "This skill is for local debugging only. Agents should not depend on it as their primary visual channel.",
            "viewer_active means the MuJoCo viewer handle is still running, not merely that render_onscreen was requested.",
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["refresh", "set_camera"]},
                "camera_name": {"type": "string"},
                "camera_id": {"type": "integer"},
                "free_camera": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "close_runtime_session",
        "summary": "Close the active environment session and clear cached runtime state.",
        "category": "session",
        "requires_env": False,
        "side_effects": "closes the active environment if one exists",
        "raw_api_equivalent": "POST /api/env/close",
        "recommended_after": ["open_runtime_session", "reset_runtime_episode", "step_runtime_action"],
        "output_signals": ["closed"],
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


def list_runtime_skills() -> dict[str, Any]:
    return {
        "skill_api_version": SKILL_API_VERSION,
        "recommended_skill_sets": {
            "catalog_agent": list(CATALOG_AGENT_SKILLS),
            "minimal_control_agent": list(MINIMAL_CONTROL_AGENT_SKILLS),
            "state_agent": list(STATE_AGENT_SKILLS),
            "vision_agent": list(VISION_AGENT_SKILLS),
            "default_agent": list(DEFAULT_AGENT_SKILLS),
            "debug_agent": list(DEBUG_AGENT_SKILLS),
        },
        "skill_set_descriptions": {
            "catalog_agent": "Discover tasks and constructor signatures without opening an environment.",
            "minimal_control_agent": "Control-oriented bootstrap for planners that already know the observation contract.",
            "state_agent": "Default choice for low-dimensional or mixed-state agents that read cached observations.",
            "vision_agent": "Prefer on-demand camera rendering over carrying image tensors in every observation payload.",
            "debug_agent": "Add viewer control and broad inspection surfaces for local diagnosis and development.",
        },
        "lifecycle_contract": {
            "session": "An open environment instance that persists until close_runtime_session or another open_runtime_session call.",
            "episode": "A reset-delimited rollout within the active session.",
            "open_starts_first_episode": True,
            "step_is_the_only_skill_that_advances_simulation": True,
            "success_and_done_are_distinct_signals": True,
            "lifecycle_phases": {
                "idle": "No active environment session is open.",
                "episode_active": "An environment session is open and the current episode is still running.",
                "episode_done": "The current episode has ended and awaits an explicit reset_runtime_episode call.",
                "episode_done_pending_auto_reset": "The current episode has ended and the next step_runtime_action call will reset before applying the action.",
            },
            "recommended_bootstrap_sequence": [
                "list_runtime_catalog",
                "describe_runtime_environment",
                "open_runtime_session",
                "inspect_action_schema",
                "inspect_runtime_observables",
            ],
            "recommended_step_loop": [
                "step_runtime_action",
                "get_runtime_status",
                "read_runtime_observation or render_runtime_camera",
            ],
        },
        "skills": deepcopy(_SKILLS),
    }


def get_runtime_skill(name: str) -> dict[str, Any] | None:
    for skill in _SKILLS:
        if skill["name"] == name:
            return deepcopy(skill)
    return None
