import argparse
import json
import sys
import time
from urllib import error, request


def _request(method: str, url: str, payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url=url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"ok": False, "http_status": exc.code, "raw_error_body": body}
        raise RuntimeError(json.dumps(parsed, ensure_ascii=False, indent=2)) from exc


def _call(method: str, url: str, payload: dict | None = None) -> dict:
    response = _request(method=method, url=url, payload=payload)
    if not response.get("ok", False):
        raise RuntimeError(json.dumps(response, ensure_ascii=False, indent=2))
    return response["data"]


def _print_section(title: str) -> None:
    print(f"\n=== {title} ===")


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Demo script for interacting with the RoboCasa runtime API server."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--port", type=int, default=8765, help="Server port")
    parser.add_argument(
        "--env-name",
        default="PickPlaceCounterToCabinet",
        help="RoboCasa task to open",
    )
    parser.add_argument(
        "--robot",
        default="PandaOmron",
        help="Robot embodiment to use when opening the environment",
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=3,
        help="How many demo steps to execute",
    )
    parser.add_argument(
        "--camera",
        default="robot0_eye_in_hand",
        help="Camera used for the render demo",
    )
    parser.add_argument(
        "--viewer-camera",
        default=None,
        help="Optional fixed camera for the on-screen viewer. Use free camera by omitting this.",
    )
    parser.add_argument(
        "--onscreen",
        action="store_true",
        help="Open a real on-screen MuJoCo viewer window while the demo runs.",
    )
    parser.add_argument(
        "--step-delay",
        type=float,
        default=0.25,
        help="Seconds to sleep after each step. Useful for watching the on-screen viewer.",
    )
    parser.add_argument(
        "--with-depth",
        action="store_true",
        help="Enable depth observations when opening the environment",
    )
    parser.add_argument(
        "--random-actions",
        action="store_true",
        help="Use sample_random_action for the step demo instead of zero actions",
    )
    parser.add_argument(
        "--manual-reset-after-open",
        action="store_true",
        help="Explicitly call the reset endpoint after open. Disabled by default because open already starts the first episode.",
    )
    parser.add_argument(
        "--close-env",
        action="store_true",
        help="Close the active environment at the end of the demo",
    )
    parser.add_argument(
        "--shutdown-server",
        action="store_true",
        help="Shut the runtime API server down at the end of the demo",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    base_url = f"http://{args.host}:{args.port}"

    try:
        _print_section("Health Check")
        health = _call("GET", f"{base_url}/healthz")
        _print_json(health)

        _print_section("Options")
        options = _call("GET", f"{base_url}/api/options")
        print(f"num_environments={len(options['environments'])}")
        print(f"num_robots={len(options['robots'])}")
        print(f"first_5_envs={options['environments'][:5]}")

        _print_section("Skills")
        skills = _call("GET", f"{base_url}/api/skills")
        print(f"skill_api_version={skills['skill_api_version']}")
        print(f"default_agent_skill_count={len(skills['recommended_skill_sets']['default_agent'])}")
        print(f"vision_agent_skill_count={len(skills['recommended_skill_sets']['vision_agent'])}")
        print(f"first_5_skills={[skill['name'] for skill in skills['skills'][:5]]}")

        _print_section("Environment Spec")
        env_spec = _call(
            "POST",
            f"{base_url}/api/options/env_spec",
            {"env_name": args.env_name},
        )
        print(f"env_name={env_spec['env_name']}")
        print(f"class_name={env_spec['class_name']}")
        print(f"module={env_spec['module']}")

        _print_section("Open Environment")
        open_payload = {
            "env_name": args.env_name,
            "robots": args.robot,
            "camera_names": [
                "robot0_agentview_left",
                "robot0_agentview_right",
                "robot0_eye_in_hand",
            ],
            "camera_widths": 128,
            "camera_heights": 128,
            "camera_depths": args.with_depth,
            "render_onscreen": args.onscreen,
            "ignore_done": True,
            "use_camera_obs": True,
            "use_object_obs": True,
            "include_data": False,
            "include_observation": False,
        }
        if args.viewer_camera is not None:
            open_payload["viewer_camera"] = args.viewer_camera
        opened = _call("POST", f"{base_url}/api/env/open", open_payload)
        print(f"opened={opened['opened']}")
        print(f"session_id={opened['session_id']}")
        print(f"episode_id={opened['episode_id']}")
        print(f"reset_count={opened['reset_count']}")
        print(f"last_reset_reason={opened['last_reset_reason']}")
        print(f"configured_cameras={opened['configured_cameras']}")
        print(f"available_cameras_count={len(opened['available_cameras'])}")
        print(f"has_renderer={opened['has_renderer']}")
        print(f"has_offscreen_renderer={opened['has_offscreen_renderer']}")
        print(f"renderer={opened['renderer']}")
        print(f"viewer={opened['viewer']}")
        print(f"num_initial_observation_keys={len(opened['observation_summary'])}")
        print(f"sample_initial_observation_keys={list(opened['observation_summary'].keys())[:10]}")

        if args.onscreen:
            _print_section("Viewer Refresh")
            viewer_status = _call("POST", f"{base_url}/api/env/viewer/refresh", {})
            _print_json(viewer_status)

        _print_section("Action Info")
        action_info = _call("POST", f"{base_url}/api/env/action", {"include_data": True})
        env_action_dim = action_info["env_action_dim"]
        print(f"env_action_dim={env_action_dim}")
        print("robots:")
        for robot in action_info["robots"]:
            print(
                f"  - index={robot['index']} name={robot['name']} action_dim={robot['action_dim']} arms={robot['arms']}"
            )

        if args.manual_reset_after_open:
            _print_section("Manual Reset")
            reset_data = _call(
                "POST",
                f"{base_url}/api/env/reset",
                {"include_data": False},
            )
            print(f"session_id={reset_data['session_id']}")
            print(f"episode_id={reset_data['episode_id']}")
            print(f"reset_count={reset_data['reset_count']}")
            print(f"reset_reason={reset_data['reset_reason']}")
            print(f"num_observation_keys={len(reset_data['observation_summary'])}")
            print(f"sample_observation_keys={list(reset_data['observation_summary'].keys())[:10]}")
        else:
            _print_section("Initial Episode")
            print("Skipping manual reset because open already started the first episode.")

        _print_section("Step Loop")
        for step_idx in range(args.steps):
            if args.random_actions:
                step_payload = {
                    "sample_random_action": True,
                    "include_data": False,
                    "include_observation": False,
                }
            else:
                step_payload = {
                    "action_vector": [0.0] * env_action_dim,
                    "include_data": False,
                    "include_observation": False,
                }
            step_data = _call("POST", f"{base_url}/api/env/step", step_payload)
            print(
                f"step={step_idx} episode_id={step_data['episode_id']} reward={step_data['reward']} done={step_data['done']} success={step_data['success']} phase={step_data['lifecycle_phase']} episode_step_count={step_data['episode_step_count']} session_step_count={step_data['session_step_count']} auto_reset_performed={step_data['auto_reset_performed']}"
            )
            if args.step_delay > 0:
                time.sleep(args.step_delay)

        _print_section("Observation Summary")
        observations = _call(
            "POST",
            f"{base_url}/api/env/observations",
            {
                "include_data": False,
            },
        )
        print(f"num_keys={len(observations['keys'])}")
        print(f"first_15_keys={observations['keys'][:15]}")

        _print_section("Observable Metadata")
        observables = _call("POST", f"{base_url}/api/env/observables", {})
        observable_names = list(observables["observables"].keys())
        print(f"num_observables={len(observable_names)}")
        print(f"first_15_observables={observable_names[:15]}")
        print(f"current_observation_keys={observables['current_observation_keys'][:10]}")

        _print_section("State Snapshot")
        state = _call(
            "POST",
            f"{base_url}/api/env/state",
            {
                "include_data": False,
                "include_sim_state": True,
                "include_scene_state": True,
            },
        )
        print(f"timestep={state['status']['timestep']}")
        print(f"done={state['status']['done']}")
        print(f"scene_layout_id={state['scene']['layout_id']}")
        print(f"scene_style_id={state['scene']['style_id']}")
        print(f"num_robots={len(state['robots'])}")

        _print_section("Render")
        render_data = _call(
            "POST",
            f"{base_url}/api/env/render",
            {
                "camera_name": args.camera,
                "width": 128,
                "height": 128,
                "depth": args.with_depth,
                "include_data": False,
            },
        )
        rgb_shape = render_data["rgb"]["shape"]
        print(f"camera={render_data['camera_name']}")
        print(f"rgb_shape={rgb_shape}")
        if args.with_depth and "depth" in render_data:
            print(f"depth_shape={render_data['depth']['shape']}")

        _print_section("Status")
        status = _call("GET", f"{base_url}/api/status")
        print(f"env_open={status['env_open']}")
        print(f"env_name={status['env_name']}")
        print(f"session_id={status['session_id']}")
        print(f"episode_id={status['episode_id']}")
        print(f"lifecycle_phase={status['lifecycle_phase']}")
        print(f"reset_count={status['reset_count']}")
        print(f"episode_step_count={status['episode_step_count']}")
        print(f"session_step_count={status['session_step_count']}")
        print(f"viewer={status['viewer']}")

        if args.close_env:
            _print_section("Close Environment")
            closed = _call("POST", f"{base_url}/api/env/close", {})
            _print_json(closed)

        if args.shutdown_server:
            _print_section("Shutdown Server")
            shutdown = _call("POST", f"{base_url}/api/server/shutdown", {})
            _print_json(shutdown)

        _print_section("Done")
        print("Demo completed successfully.")
        return 0

    except error.URLError as exc:
        print(
            "Failed to connect to the runtime API server. "
            "Make sure `python -m robocasa_runtime.scripts.runtime_api_server --host 127.0.0.1 --port 8765` is running.",
            file=sys.stderr,
        )
        print(str(exc), file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Demo failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
