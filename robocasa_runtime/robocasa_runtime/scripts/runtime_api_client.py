import argparse
import json
from pathlib import Path
from urllib import error, request


def _load_json_value(value: str | None):
    if value is None:
        return {}
    path = Path(value)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return json.loads(value)


def _http_request(method: str, url: str, payload: dict | None = None):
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


def build_parser():
    parser = argparse.ArgumentParser(
        description="Small client for the RoboCasa runtime HTTP API."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--port", type=int, default=8765, help="Server port")

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("options")
    subparsers.add_parser("skills")
    subparsers.add_parser("status")

    env_spec = subparsers.add_parser("env-spec")
    env_spec.add_argument("--env-name", required=True)

    open_cmd = subparsers.add_parser("open")
    open_cmd.add_argument(
        "--body",
        required=True,
        help="JSON string or path to a JSON file with the open payload",
    )

    reset_cmd = subparsers.add_parser("reset")
    reset_cmd.add_argument("--seed", type=int)
    reset_cmd.add_argument("--include-data", action="store_true")

    step_cmd = subparsers.add_parser("step")
    step_cmd.add_argument(
        "--body",
        required=True,
        help="JSON string or path to a JSON file with the step payload",
    )

    obs_cmd = subparsers.add_parser("observations")
    obs_cmd.add_argument("--body", default="{}")

    state_cmd = subparsers.add_parser("state")
    state_cmd.add_argument("--body", default="{}")

    render_cmd = subparsers.add_parser("render")
    render_cmd.add_argument("--body", default="{}")

    viewer_refresh_cmd = subparsers.add_parser("viewer-refresh")
    viewer_refresh_cmd.add_argument("--body", default="{}")

    viewer_camera_cmd = subparsers.add_parser("viewer-camera")
    viewer_camera_cmd.add_argument("--body", default="{}")

    invoke_skill_cmd = subparsers.add_parser("invoke-skill")
    invoke_skill_cmd.add_argument("--skill", required=True)
    invoke_skill_cmd.add_argument("--body", default="{}")

    subparsers.add_parser("action")
    subparsers.add_parser("observables")
    subparsers.add_parser("close")
    subparsers.add_parser("shutdown")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    base_url = f"http://{args.host}:{args.port}"

    if args.command == "options":
        response = _http_request("GET", f"{base_url}/api/options")
    elif args.command == "skills":
        response = _http_request("GET", f"{base_url}/api/skills")
    elif args.command == "status":
        response = _http_request("GET", f"{base_url}/api/status")
    elif args.command == "env-spec":
        response = _http_request(
            "POST",
            f"{base_url}/api/options/env_spec",
            {"env_name": args.env_name},
        )
    elif args.command == "open":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/open",
            _load_json_value(args.body),
        )
    elif args.command == "reset":
        payload = {"include_data": args.include_data}
        if args.seed is not None:
            payload["seed"] = args.seed
        response = _http_request("POST", f"{base_url}/api/env/reset", payload)
    elif args.command == "step":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/step",
            _load_json_value(args.body),
        )
    elif args.command == "observations":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/observations",
            _load_json_value(args.body),
        )
    elif args.command == "state":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/state",
            _load_json_value(args.body),
        )
    elif args.command == "render":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/render",
            _load_json_value(args.body),
        )
    elif args.command == "viewer-refresh":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/viewer/refresh",
            _load_json_value(args.body),
        )
    elif args.command == "viewer-camera":
        response = _http_request(
            "POST",
            f"{base_url}/api/env/viewer/camera",
            _load_json_value(args.body),
        )
    elif args.command == "invoke-skill":
        response = _http_request(
            "POST",
            f"{base_url}/api/skills/invoke",
            {
                "skill": args.skill,
                "input": _load_json_value(args.body),
            },
        )
    elif args.command == "action":
        response = _http_request("POST", f"{base_url}/api/env/action", {})
    elif args.command == "observables":
        response = _http_request("POST", f"{base_url}/api/env/observables", {})
    elif args.command == "close":
        response = _http_request("POST", f"{base_url}/api/env/close", {})
    elif args.command == "shutdown":
        response = _http_request("POST", f"{base_url}/api/server/shutdown", {})
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
