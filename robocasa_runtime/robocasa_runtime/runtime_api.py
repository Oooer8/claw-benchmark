import base64
import inspect
import threading
from copy import deepcopy
from typing import Any

import numpy as np

from robocasa_runtime._workspace import ensure_workspace_repo_imports
from robocasa_runtime.runtime_skills import get_runtime_skill, list_runtime_skills

ensure_workspace_repo_imports()

import robosuite
from robocasa.environments.kitchen.kitchen import REGISTERED_KITCHEN_ENVS
from robocasa.models.objects.kitchen_objects import OBJ_CATEGORIES, OBJ_GROUPS
from robocasa.models.scenes.scene_registry import LayoutType, StyleType
from robosuite.controllers import (
    ALL_COMPOSITE_CONTROLLERS,
    ALL_PART_CONTROLLERS,
    load_composite_controller_config,
)
from robosuite.models.grippers import ALL_GRIPPERS
from robosuite.robots import ALL_ROBOTS


DEFAULT_CAMERA_NAMES = [
    "robot0_agentview_left",
    "robot0_agentview_right",
    "robot0_eye_in_hand",
]
VALID_ARRAY_ENCODINGS = {"list", "base64"}


class RuntimeAPIError(RuntimeError):
    pass


def _safe_sorted_strings(values: Any) -> list[str]:
    return [str(value) for value in sorted(list(values), key=lambda item: str(item))]


def _validate_encoding(encoding: str) -> None:
    if encoding not in VALID_ARRAY_ENCODINGS:
        valid = ", ".join(sorted(VALID_ARRAY_ENCODINGS))
        raise RuntimeAPIError(f"Unsupported array encoding: {encoding}. Valid options: {valid}")


def _serialize_array(value: np.ndarray, encoding: str, include_data: bool) -> dict[str, Any]:
    array = np.asarray(value)
    payload: dict[str, Any] = {
        "type": "ndarray",
        "dtype": str(array.dtype),
        "shape": list(array.shape),
        "encoding": encoding,
    }
    if include_data:
        if encoding == "list":
            payload["data"] = array.tolist()
        elif encoding == "base64":
            payload["data"] = base64.b64encode(np.ascontiguousarray(array).tobytes()).decode(
                "ascii"
            )
        else:
            raise RuntimeAPIError(f"Unsupported array encoding: {encoding}")
    return payload


def serialize_value(value: Any, encoding: str = "list", include_data: bool = True) -> Any:
    if isinstance(value, np.ndarray):
        return _serialize_array(value=value, encoding=encoding, include_data=include_data)
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): serialize_value(val, encoding=encoding, include_data=include_data) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_value(item, encoding=encoding, include_data=include_data) for item in value]
    return str(value)


def summarize_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    summary = {}
    for key, value in mapping.items():
        if isinstance(value, np.ndarray):
            summary[key] = {
                "dtype": str(value.dtype),
                "shape": list(value.shape),
            }
        else:
            summary[key] = {"type": type(value).__name__}
    return summary


def _clean_docstring(docstring: str | None) -> str | None:
    if docstring is None:
        return None
    cleaned = inspect.cleandoc(docstring).strip()
    return cleaned or None


def _serialize_signature(callable_obj: Any) -> list[dict[str, Any]]:
    signature = inspect.signature(callable_obj)
    serialized = []
    for parameter in signature.parameters.values():
        serialized.append(
            {
                "name": parameter.name,
                "kind": str(parameter.kind),
                "default": None if parameter.default is inspect._empty else serialize_value(parameter.default),
                "annotation": None
                if parameter.annotation is inspect._empty
                else str(parameter.annotation),
            }
        )
    return serialized


def _selected_action_source(action_request: dict[str, Any]) -> str:
    candidates = []
    if "action_vector" in action_request:
        candidates.append("action_vector")
    if "action_dict" in action_request:
        candidates.append("action_dict")
    if "robot_actions" in action_request:
        candidates.append("robot_actions")
    if action_request.get("sample_random_action"):
        candidates.append("sample_random_action")

    if len(candidates) != 1:
        raise RuntimeAPIError(
            "step request must include exactly one of action_vector, action_dict, robot_actions, or sample_random_action=true"
        )
    return candidates[0]


def _collect_camera_names(env: Any) -> list[str]:
    if getattr(env, "sim", None) is None:
        return []
    names = []
    for camera_id in range(env.sim.model.ncam):
        name = env.sim.model.camera_id2name(camera_id)
        if name is not None:
            names.append(name)
    return names


def _collect_observations(env: Any, force_update: bool = False) -> dict[str, Any]:
    if getattr(env, "viewer_get_obs", False):
        return env.viewer._get_observations(force_update=force_update)
    return env._get_observations(force_update=force_update)


def _maybe_success(env: Any) -> bool | None:
    if hasattr(env, "_check_success"):
        try:
            return bool(env._check_success())
        except Exception:
            return None
    return None


def _viewer_is_active(viewer: Any) -> bool:
    if viewer is None:
        return False
    viewer_handle = getattr(viewer, "viewer", None)
    if viewer_handle is None:
        return False
    is_running = getattr(viewer_handle, "is_running", None)
    if callable(is_running):
        try:
            return bool(is_running())
        except Exception:
            return False
    return True


def _viewer_camera_name(env: Any, camera_id: int | None) -> str | None:
    if camera_id is None or camera_id < 0 or getattr(env, "sim", None) is None:
        return None
    return env.sim.model.camera_id2name(int(camera_id))


def _robot_identifier_map(env: Any) -> dict[str, int]:
    identifiers: dict[str, int] = {}
    for idx, robot in enumerate(env.robots):
        prefix = robot.robot_model.naming_prefix
        prefix_stripped = prefix[:-1] if prefix.endswith("_") else prefix
        identifiers[str(idx)] = idx
        identifiers[f"robot{idx}"] = idx
        identifiers[prefix] = idx
        identifiers[prefix_stripped] = idx
        identifiers[robot.name] = idx
    return identifiers


def _normalize_robot_actions(env: Any, robot_actions: dict[str, Any]) -> np.ndarray:
    identifier_map = _robot_identifier_map(env)
    env_actions = [np.zeros(robot.action_limits[0].shape, dtype=np.float64) for robot in env.robots]
    for raw_identifier, part_actions in robot_actions.items():
        if raw_identifier not in identifier_map:
            valid = ", ".join(sorted(identifier_map))
            raise RuntimeAPIError(
                f"Unknown robot identifier '{raw_identifier}'. Valid identifiers: {valid}"
            )
        if not isinstance(part_actions, dict):
            raise RuntimeAPIError("Each robot action payload must be a dictionary of part_name -> vector")
        robot_index = identifier_map[raw_identifier]
        normalized_actions = {}
        for part_name, vector in part_actions.items():
            normalized_actions[part_name] = np.asarray(vector, dtype=np.float64)
        env_actions[robot_index] = env.robots[robot_index].create_action_vector(normalized_actions)
    return np.concatenate(env_actions)


def _extract_env_kwargs(open_request: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    request = deepcopy(open_request)
    env_kwargs = request.pop("env_kwargs", {})
    if env_kwargs is None:
        env_kwargs = {}
    if not isinstance(env_kwargs, dict):
        raise RuntimeAPIError("env_kwargs must be a dictionary if provided")

    reserved = {
        "controller",
        "controller_configs",
        "auto_reset_on_done",
        "include_data",
        "include_observation",
        "encoding",
    }
    extras = {key: value for key, value in request.items() if key not in reserved}
    options = {key: value for key, value in request.items() if key in reserved}
    merged_env_kwargs = {**env_kwargs, **extras}
    return merged_env_kwargs, options


class RoboCasaRuntime:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.env = None
        self.env_config: dict[str, Any] | None = None
        self.session_id: str | None = None
        self.episode_id: str | None = None
        self.reset_count = 0
        self.last_reset_reason: str | None = None
        self.last_obs: dict[str, Any] | None = None
        self.last_reward: float | None = None
        self.last_done: bool = False
        self.last_info: dict[str, Any] = {}
        self.last_action_vector: np.ndarray | None = None
        self.last_action_dict: dict[str, Any] | None = None
        self.auto_reset_on_done = False
        self._pending_auto_reset = False
        self._session_counter = 0
        self._episode_counter = 0
        self.session_step_count = 0

    def _require_env(self) -> Any:
        if self.env is None:
            raise RuntimeAPIError("No environment is active. Call /api/env/open first.")
        return self.env

    def close_env(self) -> dict[str, Any]:
        with self._lock:
            if self.env is not None:
                self.env.close()
            self.env = None
            self.env_config = None
            self.session_id = None
            self.episode_id = None
            self.reset_count = 0
            self.last_reset_reason = None
            self.last_obs = None
            self.last_reward = None
            self.last_done = False
            self.last_info = {}
            self.last_action_vector = None
            self.last_action_dict = None
            self.auto_reset_on_done = False
            self._pending_auto_reset = False
            self.session_step_count = 0
            return {"closed": True}

    def _new_session_id(self) -> str:
        self._session_counter += 1
        return f"session-{self._session_counter}"

    def _new_episode_id(self) -> str:
        self._episode_counter += 1
        return f"episode-{self._episode_counter}"

    def list_options(self) -> dict[str, Any]:
        return {
            "environments": _safe_sorted_strings(REGISTERED_KITCHEN_ENVS.keys()),
            "robots": _safe_sorted_strings(ALL_ROBOTS),
            "grippers": _safe_sorted_strings(ALL_GRIPPERS),
            "part_controllers": _safe_sorted_strings(ALL_PART_CONTROLLERS),
            "composite_controllers": _safe_sorted_strings(ALL_COMPOSITE_CONTROLLERS),
            "layout_ids": [{"id": item.value, "name": item.name} for item in LayoutType if item.value > 0],
            "style_ids": [{"id": item.value, "name": item.name} for item in StyleType if item.value > 0],
            "object_categories": _safe_sorted_strings(OBJ_CATEGORIES.keys()),
            "object_groups": _safe_sorted_strings(OBJ_GROUPS.keys()),
            "default_open_request": {
                "env_name": "PickPlaceCounterToCabinet",
                "robots": "PandaOmron",
                "controller": None,
                "camera_names": DEFAULT_CAMERA_NAMES,
                "camera_widths": 128,
                "camera_heights": 128,
                "camera_depths": False,
                "render_onscreen": False,
                "viewer_camera": "robot0_agentview_center",
                "ignore_done": True,
                "use_object_obs": True,
                "use_camera_obs": True,
                "auto_reset_on_done": False,
            },
        }

    def describe_environment(self, env_name: str) -> dict[str, Any]:
        if env_name not in REGISTERED_KITCHEN_ENVS:
            valid = ", ".join(sorted(REGISTERED_KITCHEN_ENVS))
            raise RuntimeAPIError(f"Unknown environment '{env_name}'. Valid options: {valid}")
        env_cls = REGISTERED_KITCHEN_ENVS[env_name]
        return {
            "env_name": env_name,
            "class_name": env_cls.__name__,
            "module": env_cls.__module__,
            "mro": [cls.__name__ for cls in env_cls.__mro__],
            "docstring": _clean_docstring(env_cls.__doc__),
            "init_signature": _serialize_signature(env_cls.__init__),
        }

    def _seed_env(self, env: Any, seed: int | None) -> None:
        if seed is None:
            return
        env.seed = seed
        env.rng = np.random.default_rng(seed)

    def _resolve_viewer_camera_id(
        self,
        env: Any,
        camera_name: str | None = None,
        camera_id: int | None = None,
        free_camera: bool = False,
    ) -> int | None:
        if free_camera:
            return -1
        if camera_name is not None and camera_id is not None:
            raise RuntimeAPIError("Specify either camera_name or camera_id, not both")
        if camera_name is not None:
            if camera_name not in _collect_camera_names(env):
                valid = ", ".join(_collect_camera_names(env))
                raise RuntimeAPIError(
                    f"Unknown viewer camera '{camera_name}'. Valid options: {valid}"
                )
            return int(env.sim.model.camera_name2id(camera_name))
        if camera_id is not None:
            if int(camera_id) < -1 or int(camera_id) >= int(env.sim.model.ncam):
                raise RuntimeAPIError(
                    f"camera_id must be between -1 and {int(env.sim.model.ncam) - 1}"
                )
            return int(camera_id)
        return None

    def _apply_viewer_camera(self, env: Any, camera_id: int | None) -> None:
        viewer = getattr(env, "viewer", None)
        if viewer is None:
            return
        if hasattr(viewer, "set_camera"):
            viewer.set_camera(camera_id)
        inner_viewer = getattr(viewer, "viewer", None)
        if inner_viewer is None:
            return
        if camera_id is None or int(camera_id) < 0:
            inner_viewer.cam.type = 0
            inner_viewer.cam.fixedcamid = -1
        else:
            inner_viewer.cam.type = 2
            inner_viewer.cam.fixedcamid = int(camera_id)

    def _viewer_status(self, env: Any) -> dict[str, Any]:
        viewer = getattr(env, "viewer", None)
        viewer_handle = getattr(viewer, "viewer", None) if viewer is not None else None
        camera_id = getattr(viewer, "camera_id", None) if viewer is not None else None
        return {
            "enabled": bool(getattr(env, "has_renderer", False)),
            "renderer": getattr(env, "renderer", None),
            "viewer_initialized": bool(viewer is not None),
            "viewer_handle_created": bool(viewer_handle is not None),
            "viewer_active": _viewer_is_active(viewer),
            "camera_id": camera_id,
            "camera_name": _viewer_camera_name(env, camera_id),
            "available_cameras": _collect_camera_names(env),
        }

    def _refresh_onscreen_viewer(self, env: Any) -> dict[str, Any]:
        if not getattr(env, "has_renderer", False):
            return self._viewer_status(env)

        viewer = getattr(env, "viewer", None)
        if viewer is None and hasattr(env, "initialize_renderer"):
            env.initialize_renderer()
            viewer = getattr(env, "viewer", None)

        if viewer is None:
            raise RuntimeAPIError("On-screen viewer could not be initialized")

        if hasattr(viewer, "update"):
            viewer.update()
        else:
            env.render()

        return self._viewer_status(env)

    def _build_env_kwargs(self, open_request: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        env_kwargs, options = _extract_env_kwargs(open_request)
        if "env_name" not in env_kwargs:
            raise RuntimeAPIError("open request must include env_name")

        env_kwargs.setdefault("robots", "PandaOmron")
        env_kwargs.setdefault("has_renderer", False)
        env_kwargs.setdefault("has_offscreen_renderer", True)
        env_kwargs.setdefault("ignore_done", True)
        env_kwargs.setdefault("use_object_obs", True)
        env_kwargs.setdefault("use_camera_obs", True)
        env_kwargs.setdefault("camera_names", list(DEFAULT_CAMERA_NAMES))
        env_kwargs.setdefault("camera_widths", 128)
        env_kwargs.setdefault("camera_heights", 128)
        env_kwargs.setdefault("camera_depths", False)
        env_kwargs.setdefault("translucent_robot", False)

        if "viewer_camera" in env_kwargs and "render_camera" in env_kwargs:
            raise RuntimeAPIError("Use only one of viewer_camera or render_camera")
        if "viewer_camera" in env_kwargs:
            env_kwargs["render_camera"] = env_kwargs.pop("viewer_camera")

        if "render_onscreen" in env_kwargs:
            render_onscreen = bool(env_kwargs.pop("render_onscreen"))
            env_kwargs["has_renderer"] = render_onscreen
            # Keep offscreen rendering enabled by default so the runtime can still
            # expose image / depth observations while an on-screen viewer is open.
            if not render_onscreen and "has_offscreen_renderer" not in env_kwargs:
                env_kwargs["has_offscreen_renderer"] = True

        if env_kwargs.get("has_renderer", False):
            env_kwargs.setdefault("renderer", "mjviewer")

        controller_configs = options.get("controller_configs")
        if controller_configs is not None:
            env_kwargs["controller_configs"] = controller_configs
        elif "controller_configs" not in env_kwargs:
            robots = env_kwargs["robots"]
            robot_name = robots[0] if isinstance(robots, (list, tuple)) else robots
            controller_name = options.get("controller")
            env_kwargs["controller_configs"] = load_composite_controller_config(
                controller=controller_name,
                robot=robot_name,
            )

        return env_kwargs, options

    def _perform_reset(
        self,
        env: Any,
        seed: int | None,
        reason: str,
    ) -> None:
        self._seed_env(env, seed=seed)
        self.last_obs = env.reset()
        self._refresh_onscreen_viewer(env)
        self.last_reward = None
        self.last_done = False
        self.last_info = {}
        self.last_action_vector = None
        self.last_action_dict = None
        self._pending_auto_reset = False
        self.episode_id = self._new_episode_id()
        self.reset_count += 1
        self.last_reset_reason = reason

    def _lifecycle_phase(self) -> str:
        if self.env is None:
            return "idle"
        if self._pending_auto_reset:
            return "episode_done_pending_auto_reset"
        if self.last_done or bool(getattr(self.env, "done", False)):
            return "episode_done"
        return "episode_active"

    def open_env(
        self,
        open_request: dict[str, Any],
        include_data: bool = False,
        include_observation: bool = True,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env_kwargs, options = self._build_env_kwargs(open_request)
            self.close_env()

            self.env = robosuite.make(**env_kwargs)
            self.env_config = deepcopy(env_kwargs)
            self.session_id = self._new_session_id()
            self.reset_count = 0
            self.session_step_count = 0
            self.auto_reset_on_done = bool(options.get("auto_reset_on_done", False))
            self.last_reset_reason = None

            self._perform_reset(self.env, seed=env_kwargs.get("seed"), reason="open_env")

            payload = self._runtime_status(include_observation=include_observation, include_data=include_data, encoding=encoding)
            payload["opened"] = True
            payload["started_episode"] = True
            return payload

    def reset(
        self,
        seed: int | None = None,
        include_data: bool = True,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            self._perform_reset(env, seed=seed, reason="manual_reset")
            return {
                "reset": True,
                "session_id": self.session_id,
                "episode_id": self.episode_id,
                "reset_count": self.reset_count,
                "reset_reason": self.last_reset_reason,
                "observation": serialize_value(self.last_obs, encoding=encoding, include_data=include_data),
                "observation_summary": summarize_mapping(self.last_obs),
                "status": self._runtime_status(include_observation=False, include_data=False, encoding=encoding),
            }

    def _resolve_action(
        self, action_request: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, Any] | None, dict[str, Any]]:
        env = self._require_env()
        previous_episode_id = None
        auto_reset_performed = False
        if self._pending_auto_reset:
            previous_episode_id = self.episode_id
            self._perform_reset(env, seed=None, reason="auto_reset_before_step")
            auto_reset_performed = True

        action_source = _selected_action_source(action_request)

        if action_source == "action_vector":
            action_vector = np.asarray(action_request["action_vector"], dtype=np.float64)
            if action_vector.ndim != 1:
                raise RuntimeAPIError("action_vector must be a 1D numeric array")
            expected_dim = int(env.action_spec[0].shape[0])
            if int(action_vector.shape[0]) != expected_dim:
                raise RuntimeAPIError(
                    f"action_vector length mismatch. Expected {expected_dim}, got {int(action_vector.shape[0])}"
                )
            return action_vector, None, {
                "action_source": action_source,
                "auto_reset_performed": auto_reset_performed,
                "previous_episode_id": previous_episode_id,
            }

        if action_source == "robot_actions":
            robot_actions = action_request["robot_actions"]
            if not isinstance(robot_actions, dict):
                raise RuntimeAPIError("robot_actions must be a dictionary")
            return _normalize_robot_actions(env, robot_actions), deepcopy(robot_actions), {
                "action_source": action_source,
                "auto_reset_performed": auto_reset_performed,
                "previous_episode_id": previous_episode_id,
            }

        if action_source == "action_dict":
            action_dict = action_request["action_dict"]
            if len(env.robots) != 1:
                raise RuntimeAPIError(
                    "Flat action_dict is only supported for single-robot environments. Use robot_actions for multi-robot setups."
                )
            if not isinstance(action_dict, dict):
                raise RuntimeAPIError("action_dict must be a dictionary")
            normalized = {
                part_name: np.asarray(vector, dtype=np.float64)
                for part_name, vector in action_dict.items()
            }
            action_vector = env.robots[0].create_action_vector(normalized)
            return action_vector, {"robot0": deepcopy(action_dict)}, {
                "action_source": action_source,
                "auto_reset_performed": auto_reset_performed,
                "previous_episode_id": previous_episode_id,
            }

        if action_source == "sample_random_action":
            low, high = env.action_spec
            return env.rng.uniform(low=low, high=high), {"sample_random_action": True}, {
                "action_source": action_source,
                "auto_reset_performed": auto_reset_performed,
                "previous_episode_id": previous_episode_id,
            }

        raise RuntimeAPIError(f"Unsupported action source: {action_source}")

    def step(
        self,
        action_request: dict[str, Any],
        include_data: bool = True,
        include_observation: bool = True,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            action_vector, action_dict, action_meta = self._resolve_action(action_request)
            self.last_action_vector = np.asarray(action_vector, dtype=np.float64)
            self.last_action_dict = action_dict

            obs, reward, done, info = env.step(self.last_action_vector)
            self.session_step_count += 1
            self.last_obs = obs
            self.last_reward = float(reward)
            self.last_done = bool(done)
            self.last_info = info
            if done and self.auto_reset_on_done:
                self._pending_auto_reset = True

            payload = {
                "session_id": self.session_id,
                "episode_id": self.episode_id,
                "reward": self.last_reward,
                "done": self.last_done,
                "success": _maybe_success(env),
                "info": serialize_value(info, encoding=encoding, include_data=include_data),
                "pending_auto_reset": self._pending_auto_reset,
                "auto_reset_performed": action_meta["auto_reset_performed"],
                "previous_episode_id": action_meta["previous_episode_id"],
                "action_source": action_meta["action_source"],
                "lifecycle_phase": self._lifecycle_phase(),
                "episode_step_count": int(env.timestep),
                "session_step_count": self.session_step_count,
                "reset_count": self.reset_count,
                "last_reset_reason": self.last_reset_reason,
                "timestep": int(env.timestep),
            }
            if include_observation:
                payload["observation"] = serialize_value(obs, encoding=encoding, include_data=include_data)
            payload["observation_summary"] = summarize_mapping(obs)
            return payload

    def get_observations(
        self,
        keys: list[str] | None = None,
        refresh: bool = False,
        include_data: bool = True,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            observations = _collect_observations(env, force_update=refresh) if refresh else self.last_obs
            if observations is None:
                observations = _collect_observations(env, force_update=True)
            if keys is not None and not isinstance(keys, list):
                raise RuntimeAPIError("keys must be a list of observation names if provided")
            selected = observations
            if keys:
                requested_keys = [str(key) for key in keys]
                missing = [key for key in requested_keys if key not in observations]
                if missing:
                    raise RuntimeAPIError(
                        f"Requested observation keys are missing: {', '.join(missing)}"
                    )
                selected = {key: observations[key] for key in requested_keys}
            return {
                "keys": list(selected.keys()),
                "observations": serialize_value(selected, encoding=encoding, include_data=include_data),
                "summary": summarize_mapping(selected),
            }

    def get_observables(self) -> dict[str, Any]:
        with self._lock:
            env = self._require_env()
            payload = {}
            for name, observable in env._observables.items():
                payload[name] = {
                    "modality": observable.modality,
                    "enabled": bool(observable.is_enabled()),
                    "active": bool(observable.is_active()),
                }
            return {
                "observables": payload,
                "current_observation_keys": list(self.last_obs.keys()) if self.last_obs else [],
                "current_observation_summary": summarize_mapping(self.last_obs) if self.last_obs else {},
            }

    def get_action_info(
        self,
        include_data: bool = True,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            low, high = env.action_spec
            robots = []
            for index, robot in enumerate(env.robots):
                action_info = {}
                if hasattr(robot.composite_controller, "get_action_info_dict"):
                    action_info = robot.composite_controller.get_action_info_dict()
                elif hasattr(robot, "print_action_info_dict"):
                    action_info = dict(robot._action_split_indexes)
                robot_payload = {
                    "index": index,
                    "name": robot.name,
                    "naming_prefix": robot.robot_model.naming_prefix,
                    "arms": list(robot.arms),
                    "action_dim": int(robot.action_dim),
                    "action_limits": {
                        "low": serialize_value(robot.action_limits[0], encoding=encoding, include_data=include_data),
                        "high": serialize_value(robot.action_limits[1], encoding=encoding, include_data=include_data),
                    },
                    "action_info": serialize_value(action_info, encoding=encoding, include_data=True),
                }
                robots.append(robot_payload)

            return {
                "env_action_dim": int(low.shape[0]),
                "env_action_limits": {
                    "low": serialize_value(low, encoding=encoding, include_data=include_data),
                    "high": serialize_value(high, encoding=encoding, include_data=include_data),
                },
                "accepted_payload_examples": {
                    "action_vector": [0.0] * int(low.shape[0]),
                    "robot_actions": {
                        "robot0": {
                            "right": [0.0] * 6,
                            "right_gripper": [0.0],
                        }
                    },
                },
                "robots": robots,
            }

    def get_state(
        self,
        include_data: bool = False,
        encoding: str = "list",
        include_sim_state: bool = True,
        include_scene_state: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            state: dict[str, Any] = {
                "status": self._runtime_status(include_observation=False, include_data=False, encoding=encoding),
                "observables": self.get_observables()["observables"],
            }

            if include_sim_state:
                sim_state = env.sim.get_state()
                state["sim"] = {
                    "time": float(env.sim.data.time),
                    "qpos": serialize_value(env.sim.data.qpos.copy(), encoding=encoding, include_data=include_data),
                    "qvel": serialize_value(env.sim.data.qvel.copy(), encoding=encoding, include_data=include_data),
                    "ctrl": serialize_value(env.sim.data.ctrl.copy(), encoding=encoding, include_data=include_data),
                    "act": serialize_value(env.sim.data.act.copy(), encoding=encoding, include_data=include_data),
                    "state_flattened": serialize_value(
                        sim_state.flatten(), encoding=encoding, include_data=include_data
                    ),
                }

            if include_scene_state:
                state["scene"] = {
                    "object_placements": serialize_value(
                        getattr(env, "object_placements", {}),
                        encoding=encoding,
                        include_data=include_data,
                    ),
                    "fixture_placements": serialize_value(
                        getattr(env, "fxtr_placements", {}),
                        encoding=encoding,
                        include_data=include_data,
                    ),
                    "layout_id": serialize_value(getattr(env, "layout_id", None)),
                    "style_id": serialize_value(getattr(env, "style_id", None)),
                }

            robot_payloads = []
            for index, robot in enumerate(env.robots):
                robot_payloads.append(
                    {
                        "index": index,
                        "name": robot.name,
                        "naming_prefix": robot.robot_model.naming_prefix,
                        "arms": list(robot.arms),
                        "base_pos": serialize_value(getattr(robot, "base_pos", None), encoding=encoding, include_data=include_data),
                        "base_ori": serialize_value(getattr(robot, "base_ori", None), encoding=encoding, include_data=include_data),
                        "recent_qpos": serialize_value(getattr(robot, "recent_qpos", None), encoding=encoding, include_data=include_data),
                        "recent_actions": serialize_value(getattr(robot, "recent_actions", None), encoding=encoding, include_data=include_data),
                        "recent_torques": serialize_value(getattr(robot, "recent_torques", None), encoding=encoding, include_data=include_data),
                    }
                )
            state["robots"] = robot_payloads
            return state

    def refresh_viewer(self) -> dict[str, Any]:
        with self._lock:
            env = self._require_env()
            return self._refresh_onscreen_viewer(env)

    def set_viewer_camera(
        self,
        camera_name: str | None = None,
        camera_id: int | None = None,
        free_camera: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            env = self._require_env()
            if not getattr(env, "has_renderer", False):
                raise RuntimeAPIError(
                    "The active environment was opened without has_renderer=True / render_onscreen=true"
                )
            resolved_camera_id = self._resolve_viewer_camera_id(
                env,
                camera_name=camera_name,
                camera_id=camera_id,
                free_camera=free_camera,
            )
            self._apply_viewer_camera(env, resolved_camera_id)
            return self._refresh_onscreen_viewer(env)

    def render(
        self,
        camera_name: str | None = None,
        width: int | None = None,
        height: int | None = None,
        depth: bool = False,
        segmentation: bool = False,
        encoding: str = "list",
        include_data: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            env = self._require_env()
            available_cameras = _collect_camera_names(env)
            if camera_name is not None and camera_name not in available_cameras:
                valid = ", ".join(available_cameras)
                raise RuntimeAPIError(
                    f"Unknown render camera '{camera_name}'. Valid options: {valid}"
                )
            if width is None:
                width = env.camera_widths[0] if getattr(env, "camera_widths", None) else 128
            if height is None:
                height = env.camera_heights[0] if getattr(env, "camera_heights", None) else 128
            if int(width) <= 0 or int(height) <= 0:
                raise RuntimeAPIError("width and height must be positive integers")

            render_output = env.sim.render(
                width=width,
                height=height,
                camera_name=camera_name,
                depth=depth,
                segmentation=segmentation,
            )
            if depth:
                rgb, depth_map = render_output
                return {
                    "camera_name": camera_name,
                    "rgb": serialize_value(rgb, encoding=encoding, include_data=include_data),
                    "depth": serialize_value(depth_map, encoding=encoding, include_data=include_data),
                }
            return {
                "camera_name": camera_name,
                "rgb": serialize_value(render_output, encoding=encoding, include_data=include_data),
            }

    def _runtime_status(
        self,
        include_observation: bool,
        include_data: bool,
        encoding: str,
    ) -> dict[str, Any]:
        if self.env is None:
            return {
                "env_open": False,
                "lifecycle_phase": self._lifecycle_phase(),
                "session_step_count": self.session_step_count,
            }

        env = self.env
        payload = {
            "env_open": True,
            "env_name": type(env).__name__,
            "session_id": self.session_id,
            "episode_id": self.episode_id,
            "lifecycle_phase": self._lifecycle_phase(),
            "reset_count": self.reset_count,
            "last_reset_reason": self.last_reset_reason,
            "env_config": serialize_value(self.env_config, encoding=encoding, include_data=True),
            "has_renderer": bool(getattr(env, "has_renderer", False)),
            "has_offscreen_renderer": bool(getattr(env, "has_offscreen_renderer", False)),
            "renderer": getattr(env, "renderer", None),
            "viewer": self._viewer_status(env),
            "auto_reset_on_done": self.auto_reset_on_done,
            "pending_auto_reset": self._pending_auto_reset,
            "timestep": int(env.timestep),
            "episode_step_count": int(env.timestep),
            "session_step_count": self.session_step_count,
            "cur_time": float(env.cur_time),
            "done": bool(env.done),
            "success": _maybe_success(env),
            "last_reward": self.last_reward,
            "last_info": serialize_value(self.last_info, encoding=encoding, include_data=include_data),
            "last_action_vector": serialize_value(
                self.last_action_vector, encoding=encoding, include_data=include_data
            ),
            "last_action_dict": serialize_value(
                self.last_action_dict, encoding=encoding, include_data=include_data
            ),
            "available_cameras": _collect_camera_names(env),
            "configured_cameras": list(getattr(env, "camera_names", [])),
            "observation_keys": list(self.last_obs.keys()) if self.last_obs else [],
            "observation_summary": summarize_mapping(self.last_obs) if self.last_obs else {},
            "episode_meta": serialize_value(
                env.get_ep_meta() if hasattr(env, "get_ep_meta") else {},
                encoding=encoding,
                include_data=True,
            ),
        }
        if include_observation and self.last_obs is not None:
            payload["observation"] = serialize_value(
                self.last_obs, encoding=encoding, include_data=include_data
            )
        return payload

    def get_status(
        self,
        include_observation: bool = False,
        include_data: bool = False,
        encoding: str = "list",
    ) -> dict[str, Any]:
        with self._lock:
            _validate_encoding(encoding)
            return self._runtime_status(
                include_observation=include_observation,
                include_data=include_data,
                encoding=encoding,
            )

    def list_skills(self) -> dict[str, Any]:
        with self._lock:
            payload = list_runtime_skills()
            payload["status"] = self._runtime_status(
                include_observation=False,
                include_data=False,
                encoding="list",
            )
            return payload

    def invoke_skill(self, skill_name: str, skill_input: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            if skill_input is None:
                skill_input = {}
            if not isinstance(skill_input, dict):
                raise RuntimeAPIError("skill input must be a JSON object")

            skill = get_runtime_skill(skill_name)
            if skill is None:
                valid = ", ".join(sorted(item["name"] for item in list_runtime_skills()["skills"]))
                raise RuntimeAPIError(f"Unknown skill '{skill_name}'. Valid skills: {valid}")

            if skill_name == "list_runtime_catalog":
                output = self.list_options()
            elif skill_name == "describe_runtime_environment":
                env_name = skill_input.get("env_name")
                if not env_name:
                    raise RuntimeAPIError("describe_runtime_environment requires env_name")
                output = self.describe_environment(env_name)
            elif skill_name == "open_runtime_session":
                output = self.open_env(
                    open_request=skill_input,
                    include_data=bool(skill_input.get("include_data", False)),
                    include_observation=bool(skill_input.get("include_observation", True)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "get_runtime_status":
                output = self.get_status(
                    include_observation=bool(skill_input.get("include_observation", False)),
                    include_data=bool(skill_input.get("include_data", False)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "reset_runtime_episode":
                output = self.reset(
                    seed=skill_input.get("seed"),
                    include_data=bool(skill_input.get("include_data", True)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "inspect_action_schema":
                output = self.get_action_info(
                    include_data=bool(skill_input.get("include_data", True)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "inspect_runtime_observables":
                output = self.get_observables()
            elif skill_name == "step_runtime_action":
                output = self.step(
                    action_request=skill_input,
                    include_data=bool(skill_input.get("include_data", True)),
                    include_observation=bool(skill_input.get("include_observation", True)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "read_runtime_observation":
                output = self.get_observations(
                    keys=skill_input.get("keys"),
                    refresh=bool(skill_input.get("refresh", False)),
                    include_data=bool(skill_input.get("include_data", True)),
                    encoding=skill_input.get("encoding", "list"),
                )
            elif skill_name == "read_runtime_state_snapshot":
                output = self.get_state(
                    include_data=bool(skill_input.get("include_data", False)),
                    encoding=skill_input.get("encoding", "list"),
                    include_sim_state=bool(skill_input.get("include_sim_state", True)),
                    include_scene_state=bool(skill_input.get("include_scene_state", True)),
                )
            elif skill_name == "render_runtime_camera":
                output = self.render(
                    camera_name=skill_input.get("camera_name"),
                    width=skill_input.get("width"),
                    height=skill_input.get("height"),
                    depth=bool(skill_input.get("depth", False)),
                    segmentation=bool(skill_input.get("segmentation", False)),
                    encoding=skill_input.get("encoding", "list"),
                    include_data=bool(skill_input.get("include_data", True)),
                )
            elif skill_name == "control_runtime_viewer":
                mode = skill_input.get("mode", "refresh")
                if mode == "refresh":
                    output = self.refresh_viewer()
                elif mode == "set_camera":
                    output = self.set_viewer_camera(
                        camera_name=skill_input.get("camera_name"),
                        camera_id=skill_input.get("camera_id"),
                        free_camera=bool(skill_input.get("free_camera", False)),
                    )
                else:
                    raise RuntimeAPIError("control_runtime_viewer mode must be 'refresh' or 'set_camera'")
            elif skill_name == "close_runtime_session":
                output = self.close_env()
            else:
                raise RuntimeAPIError(f"Skill '{skill_name}' is recognized but has no implementation")

            return {
                "skill": skill_name,
                "input": deepcopy(skill_input),
                "output": output,
            }
