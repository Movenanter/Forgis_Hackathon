# Forgis Hackathon

Natural language to robot execution — no manual programming needed.

Type a goal. The system figures out the steps, looks up the positions, and moves the robot.

---

## The Big Idea

Programming a robot today requires expert engineers writing low-level code by hand. Every new task or layout change means a programmer.

This project replaces that with a pipeline: a natural language prompt goes in, an ABB YuMi robot executes the task.

---

## How It Works — End to End

```text
User types:  "pick the component from position A and place it at B"
                              |
                              v
                    ┌──────────────────┐
                    │   LLM Planner    │
                    │                  │
                    │  Understands the │
                    │  goal. Knows what│
                    │  locations exist.│
                    └────────┬─────────┘
                             |
                 [{"action": "pick",  "from": "right_A"},
                  {"action": "place", "to":   "right_B"}]
                             |
                             v
                    ┌──────────────────┐
                    │ Motion Primitives│
                    │ + Pose Resolver  │
                    │                  │
                    │  Expands actions │
                    │  into steps.     │
                    │  Looks up joint  │
                    │  angles from the │
                    │  registry.       │
                    └────────┬─────────┘
                             |
                 pick("right_A") expands to:
                   move_joint(approach)   ← angles from registry
                   gripper_move_to(open)
                   move_joint(interact)   ← angles from registry
                   gripper_grip_in()
                   move_joint(retreat)    ← angles from registry
                             |
                             v
                    ┌──────────────────┐
                    │  Flow Compiler   │
                    │                  │
                    │  Packs all steps │
                    │  into a          │
                    │  FlowSchema.     │
                    └────────┬─────────┘
                             |
                             v
                    ┌──────────────────┐
                    │   Flow Engine    │
                    │   (unchanged)    │
                    │                  │
                    │  Executes steps. │
                    │  Generates RAPID.│
                    │  Sends to robot. │
                    └──────────────────┘
```

---

## Key Rules

- **The LLM never outputs coordinates.** It only outputs location names like `right_A`, `right_B`.
- **All positions live in one file:** `backend/src/data/workspace/workspace_registry.json` — edit this per cell.
- **Everything else is code.** The LLM, primitives, compiler, and engine never need to change when positions change.

---

## Workspace Registry

The registry is the single source of truth for where things are in the robot cell.
It maps semantic names to calibrated joint angles for the YuMi arms.

```json
"right_A": {
  "description": "Pick position A — right arm",
  "arm": "T_ROB_R",
  "poses": {
    "approach": {
      "motion_type": "joint",
      "target_joints_deg": [94.5, -11.8, 6.5, -30.4, 13.0, 0.0],
      "external_axes": [-40.0, 9000000000, 9000000000, 9000000000, 9000000000, 9000000000],
      "speed": "v200",
      "zone": "z10"
    },
    "interact": { ... },
    "retreat":  { ... }
  }
}
```

**To add a new position:** jog the arm to the target on the teach pendant, read the 6 joint angles displayed, paste them into the registry under `target_joints_deg`. No code changes needed.

**Calibration helper script:**

```bash
cd backend/src
python -m workspace.calibrate --arm right --location right_A --pose interact
```

---

## Motion Primitives

Each primitive defines the motion template for one high-level action:

| Primitive | Steps |
| --- | --- |
| `pick(location)` | move_joint(approach) → gripper_open → move_joint(interact) → gripper_grip → move_joint(retreat) |
| `place(location)` | move_joint(approach) → move_joint(interact) → gripper_release → move_joint(retreat) |
| `go_home(location)` | move_joint(home) |

---

## Project Structure

```text
backend/src/
  llm/
    planner.py            — plan_workspace(prompt) → FlowSchema via workspace registry
  workspace/
    registry.py           — resolve_pose(location, pose) → joint angles
    primitives.py         — pick(), place(), go_home()
    compiler.py           — compile_flow(task_plan) → FlowSchema
    calibrate.py          — read current TCP from robot → ready to paste into registry
    clean_modules.py      — unload RAPID modules after a failed run
    test_pipeline.py      — run full pipeline without LLM
  data/workspace/
    workspace_registry.json  — calibrated positions (only file to edit per cell)
  flow/
    schemas.py            — FlowSchema, StepSchema, StateSchema
    executor.py           — state machine runner
    manager.py            — flow lifecycle
  skills/
    robot/                — move_joint, gripper_move_to, gripper_grip_in, gripper_grip_out
    camera/               — get_bounding_box, get_label, quality_control
    io/                   — set_digital_output, wait_digital_input
  api/
    routes/flows.py       — REST endpoints; POST /api/flows/generate triggers full pipeline
frontend/
  src/                    — React flow diagram editor + WebSocket monitor
```

---

## Testing Without the LLM

Simulate what the LLM would output and run the full compile → execute pipeline:

```bash
cd backend/src
python -m workspace.test_pipeline
```

To also POST the compiled flow to the live API and start execution:

```bash
python -m workspace.test_pipeline --send
```

---

## Calling the API Directly

Generate a flow from a prompt (hits LLM → compiler → returns graph for UI):

```bash
curl -X POST http://localhost:8000/api/flows/generate \
     -H "Content-Type: application/json" \
     -d '{"prompt": "pick from A, place at B, then go home"}'
```

---

## Running Locally

**Backend:**

```bash
cd backend
uv sync
uv run python src/main.py
# API at http://localhost:8000
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev
# UI at http://localhost:5173
```

**Environment variables (backend):**

```text
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-4o       # optional, default: gpt-4o
ROBOT_IP=192.168.125.1    # optional, default: 192.168.125.1
```
