"""
Unload non-system RAPID modules from ABB tasks.

Useful after failed test runs that left modules loaded on the controller.

Run from backend/src/:
    python -m workspace.clean_modules
    python -m workspace.clean_modules --ip 192.168.125.1
    python -m workspace.clean_modules --task T_ROB_R
    python -m workspace.clean_modules --task T_ROB_L
"""

import argparse
import os
import sys

from rws_py.rws_config import RWSConfig
from rws_py.rws_py_client import RWSPy

# System modules that must not be unloaded
SYSTEM_MODULES = {"BASE", "GRIPPER", "USER"}
DEFAULT_TASKS = ("T_ROB_R", "T_ROB_L")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Unload non-system RAPID modules from ABB tasks."
    )
    parser.add_argument("--ip", default=os.environ.get("ROBOT_IP", "192.168.125.1"))
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("ROBOT_PORT", "80")),
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("ROBOT_USER", "Default User"),
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("ROBOT_PASSWORD", "robotics"),
    )
    parser.add_argument(
        "--rw-version",
        type=int,
        default=int(os.environ.get("ABB_RW_VERSION", "6")),
        help="RobotWare version used by RWS client (default: 6 to match backend runtime).",
    )
    parser.add_argument(
        "--task",
        action="append",
        default=[],
        help="Task(s) to clean. Repeat flag for multiple values. Defaults to both YuMi arms.",
    )
    return parser


def _normalize_module_name(name: str) -> str:
    return name.strip().upper()


def _filter_unloadable_modules(modules: list[str]) -> list[str]:
    return [m for m in modules if _normalize_module_name(m) not in SYSTEM_MODULES]


def main() -> int:
    args = _build_parser().parse_args()
    tasks = args.task if args.task else list(DEFAULT_TASKS)

    config = RWSConfig(
        rw_version=args.rw_version,
        ip=args.ip,
        port=args.port,
        user=args.user,
        password=args.password,
    )

    print(
        "Connecting for cleanup "
        f"(ip={args.ip}, port={args.port}, user={args.user}, rw_version={args.rw_version})"
    )

    total_unloaded = 0
    total_failed = 0

    try:
        with RWSPy(config) as rws:
            for task in tasks:
                print(f"\n--- {task} ---")
                try:
                    before_modules = rws.rapid_list_modules(task_name=task, mod_type="ProgMod")
                except Exception as exc:
                    print(f"  Could not list modules: {exc}")
                    total_failed += 1
                    continue

                print(f"  Loaded modules before: {before_modules or []}")
                to_unload = _filter_unloadable_modules(before_modules or [])
                if not to_unload:
                    print("  No non-system modules to unload.")
                    continue

                unloaded_count = 0
                for module in to_unload:
                    try:
                        rws.rapid_unload_module(module_name=module, task_name=task)
                        unloaded_count += 1
                        print(f"  Unloaded: {module}")
                    except Exception as exc:
                        total_failed += 1
                        print(f"  Failed to unload {module}: {exc}")

                total_unloaded += unloaded_count
                try:
                    after_modules = rws.rapid_list_modules(task_name=task, mod_type="ProgMod")
                except Exception as exc:
                    after_modules = []
                    total_failed += 1
                    print(f"  Could not list modules after unload: {exc}")
                print(f"  Loaded modules after: {after_modules or []}")
                print(
                    f"  Summary for {task}: requested={len(to_unload)}, unloaded={unloaded_count}, failed={len(to_unload) - unloaded_count}"
                )
    except SystemExit as exc:
        print(f"Failed to connect or authenticate for cleanup: {exc}")
        print(
            "Hint: this script defaults to backend runtime settings "
            "(rw_version=6, HTTP/digest-style). If your controller is configured differently, "
            "override --rw-version/--port/--user/--password."
        )
        return 1
    except Exception as exc:
        print(f"Failed to connect or authenticate for cleanup: {exc}")
        print(
            "Hint: this script defaults to backend runtime settings "
            "(rw_version=6, HTTP/digest-style). If your controller is configured differently, "
            "override --rw-version/--port/--user/--password."
        )
        return 1

    print(
        f"\nCleanup done: tasks={tasks}, total_unloaded={total_unloaded}, total_failures={total_failed}"
    )
    return 0 if total_failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
