"""
Manual pipeline test — run this without the LLM to verify the full stack.

Simulates what the LLM planner would output, then runs it through
primitives + compiler and optionally posts it to the live API.

Run from backend/src/:
    python -m workspace.test_pipeline
"""

import json
import sys

# --- Step 1: Fake LLM output (hardcode what the LLM should produce) ---

TASK_PLAN = [
    {"action": "pick",  "from": "right_A"},
    {"action": "place", "to":   "right_B"},
]

print("=== Step 1: Task plan (simulated LLM output) ===")
print(json.dumps(TASK_PLAN, indent=2))


# --- Step 2: Run through the compiler ---

from workspace import compile_flow, get_registry

print("\n=== Step 2: Workspace registry ===")
reg = get_registry()
print(reg.describe_for_llm())

print("\n=== Step 3: resolve_pose() check ===")
print("right_A / approach:", reg.resolve_pose("right_A", "approach"))
print("right_A / interact:", reg.resolve_pose("right_A", "interact"))
print("right_B / interact:", reg.resolve_pose("right_B", "interact"))

print("\n=== Step 4: compile_flow() ===")
flow = compile_flow(TASK_PLAN, flow_id="test_pick_and_place")
print(json.dumps(flow.model_dump(), indent=2))


# --- Step 3: Optionally POST to the live API ---

if "--send" in sys.argv:
    import requests

    BASE = "http://localhost:8000/api"

    print("\n=== Step 5: Posting flow to API ===")
    r = requests.post(f"{BASE}/flows", json=flow.model_dump())
    print(f"POST /flows → {r.status_code}: {r.text}")

    print("\n=== Step 6: Starting flow ===")
    r = requests.post(f"{BASE}/flows/{flow.id}/start")
    print(f"POST /flows/{flow.id}/start → {r.status_code}: {r.text}")
