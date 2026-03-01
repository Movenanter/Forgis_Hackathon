"""
Calibration helper — read current joint angles from the ABB robot and
print them formatted ready to paste into workspace_registry.json.

Since all motion is move_joint, you need joint angles — NOT TCP cartesian positions.

Workflow for each pose (approach / interact / retreat):
  1. Jog the robot arm to the desired position using the teach pendant
  2. Run this script with the correct --pose flag
  3. Copy the printed JSON into workspace_registry.json under the correct location

Run from backend/src/:
    python -m workspace.calibrate --arm right --location right_A --pose approach
    python -m workspace.calibrate --arm right --location right_A --pose interact
    python -m workspace.calibrate --arm right --location right_A --pose retreat
    python -m workspace.calibrate --arm right --location right_home --pose home

Arguments:
    --arm       right | left
    --location  name of the location in the registry (e.g. right_A)
    --pose      which pose you jogged to: approach | interact | retreat | home
    --ip        robot IP (default: 192.168.125.1)
"""

import argparse
import json
import os
import sys

# YuMi mech unit names for each arm
MECH_UNITS = {
    "right": os.environ.get("MECH_UNIT_RIGHT", "ROB_R"),
    "left":  os.environ.get("MECH_UNIT_LEFT",  "ROB_L"),
}


def read_joints(ip: str, arm: str) -> tuple[list[float], list[float]]:
    """Connect to ABB and read current joint angles for the given arm.

    Returns:
        robot_joints   — 6 floats, degrees (rax_1 .. rax_6)
        external_axes  — 6 floats (eax_a .. eax_f); unused axes are 9e9
    """
    from rws_py.rws_config import RWSConfig
    from rws_py.rws_py_client import RWSPy

    mech_unit = MECH_UNITS[arm]
    config = RWSConfig(rw_version=7, ip=ip, port="80", user="Default User", password="robotics")

    with RWSPy(config) as rws:
        joints, ext = rws.robot_get_joint_positions(mech_unit=mech_unit)

    return joints, ext


def main():
    parser = argparse.ArgumentParser(
        description="Read current robot joint angles and format for workspace registry"
    )
    parser.add_argument("--arm",      required=True, choices=["right", "left"])
    parser.add_argument("--location", required=True, help="Registry location name, e.g. right_A")
    parser.add_argument("--pose",     required=True, choices=["approach", "interact", "retreat", "home"])
    parser.add_argument("--ip",       default="192.168.125.1")
    args = parser.parse_args()

    mech_unit = MECH_UNITS[args.arm]
    task_name = f"T_ROB_{'R' if args.arm == 'right' else 'L'}"

    print(f"Reading joint angles from {args.ip} — arm: {args.arm} ({mech_unit}) ...")

    try:
        robot_joints, external_axes = read_joints(args.ip, args.arm)
    except Exception as e:
        print(f"ERROR: Could not read from robot — {e}")
        sys.exit(1)

    print(f"\nRaw joints:  {[round(v, 2) for v in robot_joints]}")
    print(f"Ext axes:    {[round(v, 2) for v in external_axes]}")

    speed = "v100" if args.pose == "interact" else ("v400" if args.pose == "home" else "v200")
    zone  = "fine" if args.pose in ("interact", "home") else "z10"

    pose_data = {
        "motion_type": "joint",
        "target_joints_deg": [round(v, 2) for v in robot_joints],
        "external_axes": [round(v, 2) for v in external_axes],
        "speed": speed,
        "zone": zone,
    }

    print(f'\n--- Paste this as "{args.pose}" under "{args.location}" in workspace_registry.json ---\n')
    print(json.dumps({args.pose: pose_data}, indent=2))
    print(f'\n(arm for this location: "{task_name}")')


if __name__ == "__main__":
    main()
