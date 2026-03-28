from .runtime_skills import get_runtime_skill, list_runtime_skills

__all__ = ["RoboCasaRuntime", "RuntimeAPIError", "get_runtime_skill", "list_runtime_skills"]


def __getattr__(name: str):
    if name in {"RoboCasaRuntime", "RuntimeAPIError"}:
        from .runtime_api import RoboCasaRuntime, RuntimeAPIError

        exports = {
            "RoboCasaRuntime": RoboCasaRuntime,
            "RuntimeAPIError": RuntimeAPIError,
        }
        return exports[name]
    raise AttributeError(f"module 'robocasa_runtime' has no attribute {name!r}")
