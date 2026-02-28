"""
Calibration helper — read current TCP position from the ABB robot and
print it formatted ready to paste into workspace_registry.json.

Workflow:
  1. Jog the robot arm to the desired position using the teach pendant
  2. Run this script
  3. Copy the printed JSON into workspace_registry.json under the correct location

Run from backend/src/:
    python -m workspace.calibrate --arm right --location right_A --pose interact
    python -m workspace.calibrate --arm right --location right_A --pose approach

Arguments:
    --arm       right | left
    --location  name of the location in the registry (e.g. right_A)
    --pose      which pose you jogged to: approach | interact | retreat
    --ip        robot IP (default: 192.168.125.1)
    --approach-offset  Z offset in mm added to interact Z for approach/retreat (default: 150)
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


def read_tcp(ip: str, arm: str) -> tuple[list[float], list[float], list[int]]:
    """Connect to ABB and read current TCP cartesian position for the given arm."""
    from rws_py.rws_config import RWSConfig
    from rws_py.rws_py_client import RWSPy

    mech_unit = MECH_UNITS[arm]
    config = RWSConfig(rw_version=7, ip=ip, port="80", user="Default User", password="robotics")

    with RWSPy(config) as rws:
        pose, confdata = rws.robot_get_cartesian(mech_unit=mech_unit)

    x, y, z, q1, q2, q3, q4 = pose
    return [x, y, z], [q1, q2, q3, q4], confdata


def main():
    parser = argparse.ArgumentParser(description="Read current robot TCP and format for workspace registry")
    parser.add_argument("--arm",      required=True, choices=["right", "left"])
    parser.add_argument("--location", required=True, help="Registry location name, e.g. right_A")
    parser.add_argument("--pose",     required=True, choices=["approach", "interact", "retreat"])
    parser.add_argument("--ip",       default="192.168.125.1")
    parser.add_argument("--approach-offset", type=float, default=150.0,
                        help="Z offset in mm above interact for approach/retreat poses")
    args = parser.parse_args()

    print(f"Reading TCP position from {args.ip} — arm: {args.arm} ({MECH_UNITS[args.arm]}) ...")

    try:
        position_mm, orientation_quat, confdata = read_tcp(args.ip, args.arm)
    except Exception as e:
        print(f"ERROR: Could not read from robot — {e}")
        sys.exit(1)

    print(f"Raw TCP: position={position_mm}, quat={orientation_quat}, conf={confdata}\n")

    # If reading the interact pose, also generate approach/retreat automatically
    if args.pose == "interact":
        approach_position = [position_mm[0], position_mm[1], position_mm[2] + args.approach_offset]

        print("--- Paste this into your workspace_registry.json ---\n")
        print(f'"{args.location}": {{')
        print(f'  "description": "{args.location} — {args.arm} arm",')
        print(f'  "type": "pick_zone",')
        print(f'  "arm": "T_ROB_{"R" if args.arm == "right" else "L"}",')
        print(f'  "poses": {{')

        for pose_name, pos in [("approach", approach_position), ("interact", position_mm), ("retreat", approach_position)]:
            pose_data = {
                "motion_type": "linear",
                "position_mm": [round(v, 2) for v in pos],
                "orientation_quat": [round(v, 6) for v in orientation_quat],
                "confdata": confdata,
                "speed": "v200" if pose_name != "interact" else "v100",
                "zone": "z10" if pose_name != "interact" else "fine",
            }
            print(f'    "{pose_name}": {json.dumps(pose_data, indent=6).replace(chr(10), chr(10) + "    ")},')

        print("  }")
        print("}")

    else:
        # Just print the single pose
        pose_data = {
            "motion_type": "linear",
            "position_mm": [round(v, 2) for v in position_mm],
            "orientation_quat": [round(v, 6) for v in orientation_quat],
            "confdata": confdata,
            "speed": "v100" if args.pose == "interact" else "v200",
            "zone": "fine" if args.pose == "interact" else "z10",
        }
        print(f'--- Paste this as "{args.pose}" under "{args.location}" ---\n')
        print(json.dumps({args.pose: pose_data}, indent=2))


if __name__ == "__main__":
    main()
