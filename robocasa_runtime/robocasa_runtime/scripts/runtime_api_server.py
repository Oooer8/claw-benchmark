import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from traceback import format_exc
from urllib.parse import urlparse

from robocasa_runtime.runtime_api import RoboCasaRuntime, RuntimeAPIError


class RuntimeAPIServer(HTTPServer):
    def __init__(self, server_address, request_handler_class, runtime: RoboCasaRuntime):
        super().__init__(server_address, request_handler_class)
        self.runtime = runtime


class RuntimeAPIHandler(BaseHTTPRequestHandler):
    server_version = "RoboCasaRuntimeAPI/0.1"

    def log_message(self, format, *args):
        return

    def _send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length == 0:
            return {}
        raw_body = self.rfile.read(content_length)
        if not raw_body:
            return {}
        return json.loads(raw_body.decode("utf-8"))

    def _success(self, data, status=HTTPStatus.OK):
        self._send_json({"ok": True, "data": data}, status=status)

    def _error(self, error, status=HTTPStatus.BAD_REQUEST):
        self._send_json(
            {
                "ok": False,
                "error": {
                    "type": type(error).__name__,
                    "message": str(error),
                },
            },
            status=status,
        )

    def do_GET(self):
        runtime = self.server.runtime
        route = urlparse(self.path).path
        try:
            if route == "/api/options":
                self._success(runtime.list_options())
                return
            if route == "/api/skills":
                self._success(runtime.list_skills())
                return
            if route == "/api/status":
                self._success(runtime.get_status())
                return
            if route == "/healthz":
                self._success({"healthy": True})
                return
            self._error(RuntimeAPIError(f"Unknown GET endpoint: {route}"), status=HTTPStatus.NOT_FOUND)
        except RuntimeAPIError as error:
            self._error(error, status=HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self._send_json(
                {
                    "ok": False,
                    "error": {
                        "type": type(error).__name__,
                        "message": str(error),
                        "traceback": format_exc(),
                    },
                },
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def do_POST(self):
        runtime = self.server.runtime
        route = urlparse(self.path).path
        try:
            body = self._read_json()
            if route == "/api/options/env_spec":
                env_name = body.get("env_name")
                if not env_name:
                    raise RuntimeAPIError("env_name is required")
                self._success(runtime.describe_environment(env_name))
                return
            if route == "/api/skills/invoke":
                skill_name = body.get("skill") or body.get("skill_name")
                if not skill_name:
                    raise RuntimeAPIError("skill is required")
                self._success(runtime.invoke_skill(skill_name=skill_name, skill_input=body.get("input", {})))
                return
            if route == "/api/env/open":
                self._success(
                    runtime.open_env(
                        open_request=body,
                        include_data=bool(body.get("include_data", False)),
                        include_observation=bool(body.get("include_observation", True)),
                        encoding=body.get("encoding", "list"),
                    )
                )
                return
            if route == "/api/env/reset":
                self._success(
                    runtime.reset(
                        seed=body.get("seed"),
                        include_data=bool(body.get("include_data", True)),
                        encoding=body.get("encoding", "list"),
                    )
                )
                return
            if route == "/api/env/step":
                self._success(
                    runtime.step(
                        action_request=body,
                        include_data=bool(body.get("include_data", True)),
                        include_observation=bool(body.get("include_observation", True)),
                        encoding=body.get("encoding", "list"),
                    )
                )
                return
            if route == "/api/env/observations":
                self._success(
                    runtime.get_observations(
                        keys=body.get("keys"),
                        refresh=bool(body.get("refresh", False)),
                        include_data=bool(body.get("include_data", True)),
                        encoding=body.get("encoding", "list"),
                    )
                )
                return
            if route == "/api/env/observables":
                self._success(runtime.get_observables())
                return
            if route == "/api/env/action":
                self._success(
                    runtime.get_action_info(
                        include_data=bool(body.get("include_data", True)),
                        encoding=body.get("encoding", "list"),
                    )
                )
                return
            if route == "/api/env/state":
                self._success(
                    runtime.get_state(
                        include_data=bool(body.get("include_data", False)),
                        encoding=body.get("encoding", "list"),
                        include_sim_state=bool(body.get("include_sim_state", True)),
                        include_scene_state=bool(body.get("include_scene_state", True)),
                    )
                )
                return
            if route == "/api/env/render":
                self._success(
                    runtime.render(
                        camera_name=body.get("camera_name"),
                        width=body.get("width"),
                        height=body.get("height"),
                        depth=bool(body.get("depth", False)),
                        segmentation=bool(body.get("segmentation", False)),
                        encoding=body.get("encoding", "list"),
                        include_data=bool(body.get("include_data", True)),
                    )
                )
                return
            if route == "/api/env/viewer/refresh":
                self._success(runtime.refresh_viewer())
                return
            if route == "/api/env/viewer/camera":
                self._success(
                    runtime.set_viewer_camera(
                        camera_name=body.get("camera_name"),
                        camera_id=body.get("camera_id"),
                        free_camera=bool(body.get("free_camera", False)),
                    )
                )
                return
            if route == "/api/env/close":
                self._success(runtime.close_env())
                return
            if route == "/api/server/shutdown":
                self._success({"shutting_down": True})
                # HTTPServer is single-threaded on purpose so local GUI viewer work
                # stays on a stable runtime thread. Shutdown must therefore happen
                # from a helper thread to avoid deadlocking the active request.
                import threading

                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return

            self._error(RuntimeAPIError(f"Unknown POST endpoint: {route}"), status=HTTPStatus.NOT_FOUND)
        except RuntimeAPIError as error:
            self._error(error, status=HTTPStatus.BAD_REQUEST)
        except Exception as error:
            self._send_json(
                {
                    "ok": False,
                    "error": {
                        "type": type(error).__name__,
                        "message": str(error),
                        "traceback": format_exc(),
                    },
                },
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )


def parse_args():
    parser = argparse.ArgumentParser(
        description="Persistent RoboCasa runtime HTTP API server."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=8765, help="Bind port")
    return parser.parse_args()


def main():
    args = parse_args()
    runtime = RoboCasaRuntime()
    server = RuntimeAPIServer((args.host, args.port), RuntimeAPIHandler, runtime=runtime)
    print(f"RoboCasa runtime API listening on http://{args.host}:{args.port}")
    print("Serving requests on a single runtime thread to keep on-screen viewer behavior stable.")
    print("Use POST /api/server/shutdown to stop the service.")
    try:
        server.serve_forever()
    finally:
        runtime.close_env()
        server.server_close()


if __name__ == "__main__":
    main()
