#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib import error, request


def _workspace_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _repo_pythonpath() -> str:
    workspace_root = _workspace_root()
    entries = [
        str(workspace_root / "robocasa"),
        str(workspace_root / "robosuite"),
        str(workspace_root / "robocasa_runtime"),
    ]
    current = os.environ.get("PYTHONPATH")
    if current:
        entries.append(current)
    return ":".join(entries)


def _request(method: str, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url=url, data=data, headers=headers, method=method)
    with request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def _call(method: str, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    response = _request(method=method, url=url, payload=payload)
    if not response.get("ok", False):
        raise RuntimeError(json.dumps(response, ensure_ascii=False, indent=2))
    return response["data"]


def _wait_for_health(base_url: str, timeout_s: float) -> None:
    deadline = time.time() + timeout_s
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            _call("GET", f"{base_url}/healthz")
            return
        except Exception as exc:  # pragma: no cover - best-effort polling
            last_error = exc
            time.sleep(0.25)
    raise RuntimeError(f"Runtime API did not become healthy in time: {last_error}")


def _start_server(host: str, port: int, display: str | None, mujoco_gl: str) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = _repo_pythonpath()
    if display:
        env["DISPLAY"] = display
    env.setdefault("MUJOCO_GL", mujoco_gl)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "robocasa_runtime.scripts.runtime_api_server",
            "--host",
            host,
            "--port",
            str(port),
        ],
        cwd=_workspace_root(),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return process


def _window_probe() -> dict[str, Any]:
    if not os.environ.get("DISPLAY"):
        return {"checked": False, "reason": "DISPLAY is unset"}
    if shutil.which("xwininfo") is None:
        return {"checked": False, "reason": "xwininfo is unavailable"}

    result = subprocess.run(
        ["xwininfo", "-root", "-tree"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return {
            "checked": False,
            "reason": "xwininfo failed",
            "stderr": result.stderr.strip(),
        }

    matches = [
        line.strip()
        for line in result.stdout.splitlines()
        if "MuJoCo" in line or "mujoco" in line
    ]
    return {
        "checked": True,
        "found": bool(matches),
        "matches": matches[:5],
    }


def _color_probe(base_url: str, camera_name: str, width: int, height: int) -> dict[str, Any]:
    import numpy as np

    payload = _call(
        "POST",
        f"{base_url}/api/env/render",
        {
            "camera_name": camera_name,
            "width": width,
            "height": height,
            "include_data": True,
            "encoding": "list",
        },
    )
    rgb = np.asarray(payload["rgb"]["data"], dtype=np.uint8)
    means = rgb.reshape(-1, 3).mean(axis=0)
    stds = rgb.reshape(-1, 3).std(axis=0)
    return {
        "camera_name": camera_name,
        "mean_rgb": [float(value) for value in means],
        "std_rgb": [float(value) for value in stds],
        "equal_channels": bool(
            np.all(rgb[:, :, 0] == rgb[:, :, 1]) and np.all(rgb[:, :, 1] == rgb[:, :, 2])
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Small end-to-end smoke test for RoboCasa Runtime onscreen viewer flows."
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--env-name", default="PickPlaceCounterToCabinet")
    parser.add_argument("--robot", default="PandaOmron")
    parser.add_argument("--viewer-camera", default="robot0_frontview")
    parser.add_argument("--steps", type=int, default=30)
    parser.add_argument("--step-delay", type=float, default=0.08)
    parser.add_argument("--health-timeout", type=float, default=20.0)
    parser.add_argument("--start-server", action="store_true")
    parser.add_argument("--display", default=None, help="Override DISPLAY when starting the server")
    parser.add_argument("--mujoco-gl", default="glfw")
    parser.add_argument("--skip-window-check", action="store_true")
    parser.add_argument("--skip-color-check", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    base_url = f"http://{args.host}:{args.port}"
    started_server: subprocess.Popen[str] | None = None
    summary: dict[str, Any] = {
        "base_url": base_url,
        "env_name": args.env_name,
        "robot": args.robot,
        "viewer_camera": args.viewer_camera,
        "steps": args.steps,
    }

    try:
        if args.start_server:
            started_server = _start_server(
                host=args.host,
                port=args.port,
                display=args.display,
                mujoco_gl=args.mujoco_gl,
            )
        _wait_for_health(base_url=base_url, timeout_s=args.health_timeout)
        summary["healthz"] = "ok"

        open_data = _call(
            "POST",
            f"{base_url}/api/env/open",
            {
                "env_name": args.env_name,
                "robots": args.robot,
                "render_onscreen": True,
                "viewer_camera": args.viewer_camera,
                "ignore_done": True,
                "use_camera_obs": False,
                "use_object_obs": True,
                "include_data": False,
                "include_observation": False,
            },
        )
        summary["open_viewer"] = open_data.get("viewer", {})

        if not args.skip_window_check:
            time.sleep(1.0)
            summary["window_probe"] = _window_probe()

        step_snapshots: list[dict[str, Any]] = []
        for step_idx in range(args.steps):
            step_data = _call(
                "POST",
                f"{base_url}/api/env/step",
                {
                    "sample_random_action": True,
                    "include_data": False,
                    "include_observation": False,
                },
            )
            if step_idx in {0, max(args.steps // 2, 0), max(args.steps - 1, 0)}:
                step_snapshots.append(
                    {
                        "step_index": step_idx,
                        "session_step_count": step_data["session_step_count"],
                        "reward": step_data["reward"],
                        "done": step_data["done"],
                        "success": step_data["success"],
                    }
                )
            if args.step_delay > 0:
                time.sleep(args.step_delay)
        summary["step_samples"] = step_snapshots

        status_data = _call("GET", f"{base_url}/api/status")
        summary["final_viewer"] = status_data.get("viewer", {})

        if not args.skip_color_check:
            summary["color_probe"] = _color_probe(
                base_url=base_url,
                camera_name=args.viewer_camera,
                width=128,
                height=128,
            )

        failures: list[str] = []
        open_viewer = summary.get("open_viewer", {})
        final_viewer = summary.get("final_viewer", {})
        if not open_viewer.get("viewer_initialized"):
            failures.append("viewer_initialized was false after open")
        if not open_viewer.get("viewer_handle_created"):
            failures.append("viewer_handle_created was false after open")
        if "viewer_active" in final_viewer and not final_viewer.get("viewer_active"):
            failures.append("viewer_active was false in final runtime status")
        window_probe = summary.get("window_probe")
        if isinstance(window_probe, dict) and window_probe.get("checked") and not window_probe.get("found"):
            failures.append("desktop window probe did not find a MuJoCo window")
        color_probe = summary.get("color_probe")
        if isinstance(color_probe, dict) and color_probe.get("equal_channels"):
            failures.append("color probe found identical RGB channels; scene appears grayscale")

        summary["ok"] = not failures
        summary["failures"] = failures
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if not failures else 1
    finally:
        try:
            _call("POST", f"{base_url}/api/env/close", {})
        except Exception:
            pass
        if started_server is not None:
            try:
                _call("POST", f"{base_url}/api/server/shutdown", {})
            except Exception:
                pass
            try:
                started_server.wait(timeout=10)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive cleanup
                started_server.kill()


if __name__ == "__main__":
    raise SystemExit(main())
