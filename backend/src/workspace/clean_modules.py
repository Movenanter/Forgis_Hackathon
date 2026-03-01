"""
Unload all user RAPID program modules from the controller.

Useful after failed test runs that left modules loaded on the robot.

Run from backend/src/:
    python -m workspace.clean_modules
    python -m workspace.clean_modules --ip 192.168.125.1
    python -m workspace.clean_modules --task T_ROB_R
    python -m workspace.clean_modules --task T_ROB_L
"""

import argparse

from rws_py.rws_config import RWSConfig
from rws_py.rws_py_client import RWSPy

# System modules that must not be unloaded
SYSTEM_MODULES = {"BASE", "GRIPPER", "user"}

parser = argparse.ArgumentParser()
parser.add_argument("--ip",   default="192.168.125.1")
parser.add_argument("--task", default=None, help="Specific task to clean (e.g. T_ROB_R). Cleans both arms if omitted.")
args = parser.parse_args()

tasks = [args.task] if args.task else ["T_ROB_R", "T_ROB_L"]

config = RWSConfig(rw_version=7, ip=args.ip, port="80", user="Default User", password="robotics")

with RWSPy(config) as rws:
    for task in tasks:
        print(f"\n--- {task} ---")
        try:
            modules = rws.rapid_list_modules(task_name=task, mod_type="ProgMod")
        except Exception as e:
            print(f"  Could not list modules: {e}")
            continue

        to_unload = [m for m in modules if m not in SYSTEM_MODULES]

        if not to_unload:
            print("  No user modules loaded.")
            continue

        for module in to_unload:
            try:
                rws.rapid_unload_module(module_name=module, task_name=task)
                print(f"  Unloaded: {module}")
            except Exception as e:
                print(f"  Failed to unload {module}: {e}")
