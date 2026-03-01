"""
Standalone test script: list all RWS IO signals from the ABB controller.

Run from the backend/src directory (so rws_py is on sys.path):
    python test_list_signals.py [--ip 192.168.125.1] [--filter gripper]

Prints every signal the controller exposes, sorted by name.
Use --filter to narrow results (case-insensitive substring match on signal name).
"""

import argparse
import os
import sys

# ── resolve rws_py on sys.path (same trick as abb_node.py) ──────────────────
_RWS_PY_PATH = os.path.join(
    os.path.dirname(__file__),
    "..", "BETR-XP-LLM", "rws_py", "rws_py",
)
if _RWS_PY_PATH not in sys.path:
    sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "BETR-XP-LLM", "rws_py")))

from rws_py.rws_config import RWSConfig  # noqa: E402
from rws_py.rws_py_client import RWSPy   # noqa: E402


def list_signals(
    ip: str,
    port: str,
    user: str,
    password: str,
    filter_str: str = "",
) -> None:
    print(f"\nConnecting to ABB controller at {ip}:{port} as '{user}' …\n")

    with RWSPy(
        RWSConfig(rw_version=6, ip=ip, port=port, user=user, password=password),
        debug_mode=False,
    ) as rws:
        print("Connected. Fetching IO signals …\n")
        signals: dict = rws.ios_get_signals()

    if not signals:
        print("No signals returned from controller.")
        return

    # Optional substring filter
    if filter_str:
        signals = {
            name: info
            for name, info in signals.items()
            if filter_str.lower() in name.lower()
        }
        if not signals:
            print(f"No signals matching '{filter_str}'.")
            return

    # Column widths
    name_w  = max(len(n) for n in signals) + 2
    type_w  = max(len(v.get("type", "")) for v in signals.values()) + 2
    cat_w   = max((len(v.get("category", "") or "") for v in signals.values()), default=8) + 2

    header = f"{'SIGNAL NAME':<{name_w}}  {'TYPE':<{type_w}}  {'CATEGORY':<{cat_w}}  VALUE   LSTATE"
    print(header)
    print("-" * len(header))

    for name in sorted(signals):
        info = signals[name]
        sig_type  = info.get("type", "?")
        category  = info.get("category") or ""
        lvalue    = info.get("lvalue", "?")
        lstate    = info.get("lstate", "?")
        print(f"{name:<{name_w}}  {sig_type:<{type_w}}  {category:<{cat_w}}  {lvalue!s:<7} {lstate}")

    print(f"\nTotal: {len(signals)} signal(s)")


def main() -> None:
    parser = argparse.ArgumentParser(description="List RWS IO signals from ABB controller.")
    parser.add_argument("--ip",       default=os.environ.get("ROBOT_IP",       "192.168.125.1"))
    parser.add_argument("--port",     default=os.environ.get("ROBOT_PORT",     "80"))
    parser.add_argument("--user",     default=os.environ.get("ROBOT_USER",     "Default User"))
    parser.add_argument("--password", default=os.environ.get("ROBOT_PASSWORD", "robotics"))
    parser.add_argument(
        "--filter", "-f", default="",
        help="Case-insensitive substring to filter signal names (e.g. 'grip', 'hand', 'smart')",
    )
    args = parser.parse_args()

    list_signals(
        ip=args.ip,
        port=args.port,
        user=args.user,
        password=args.password,
        filter_str=args.filter,
    )


if __name__ == "__main__":
    main()
