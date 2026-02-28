# Forgis Hackathon

Natural language to robot execution — no manual programming needed.

Type a goal. The system composes the skills, resolves the geometry, and moves the robot.

---

## The Big Idea

Programming a robot cell today requires expert roboticists writing low-level code by hand. Every new task or layout change means a programmer.

This project replaces that with a 4-layer pipeline: a natural language prompt goes in, a robot executes the task.

---

## From Prompt to Robot — The 4 Layers

```text
"pick the component from position A and place it at position B"
                          |
                          v
            ┌─────────────────────────┐
            │     Layer 1             │
            │     LLM Planner         │
            │                         │
            │  Understands the goal.  │
            │  Outputs symbolic       │
            │  actions — no coords.   │
            └────────────┬────────────┘
                         |
              [{"action": "pick",  "from": "right_A"},
               {"action": "place", "to":   "right_B"}]
                         |
                         v
            ┌─────────────────────────┐
            │     Layer 2             │
            │     Motion Primitives   │
            │     + Pose Resolver     │
            │                         │
            │  Expands each action    │
            │  into a sequence of     │
            │  skill steps.           │
            │  Resolves location      │
            │  names to real robot    │
            │  coordinates from the   │
            │  Workspace Registry.    │
            └────────────┬────────────┘
                         |
              pick("right_A") →
                move_linear(approach)   ← coords from registry
                gripper_move_to(open)
                move_linear(interact)   ← coords from registry
                gripper_grip_in()
                move_linear(retreat)    ← coords from registry
                         |
                         v
            ┌─────────────────────────┐
            │     Layer 3             │
            │     Flow Compiler       │
            │                         │
            │  Flattens all steps     │
            │  into a valid           │
            │  FlowSchema — the       │
            │  format the engine      │
            │  already understands.   │
            └────────────┬────────────┘
                         |
                         v
            ┌─────────────────────────┐
            │     Layer 4             │
            │     Flow Engine         │
            │     (unchanged)         │
            │                         │
            │  Executes each step.    │
            │  Calls the skill.       │
            │  Generates RAPID code.  │
            │  Sends to ABB robot.    │
            └─────────────────────────┘
```

---

## Key Design Rules

- **The LLM never outputs coordinates.** It only outputs location names and actions.
- **All geometry lives in one place:** `backend/src/data/workspace/workspace_registry.json`
- **Primitives group skills** into meaningful actions: `pick = approach + open + grasp + lift`
- **The flow engine is untouched.** Layers 1–3 feed into it without modifying it.

---

## Workspace Registry

The registry is the spatial ground truth of the robot cell. It maps semantic names to real calibrated robot positions.

```json
"right_A": {
  "description": "Pick position A — right arm",
  "arm": "T_ROB_R",
  "poses": {
    "approach": { "position_mm": [350, 100, 300], "orientation_quat": [1,0,0,0], ... },
    "interact": { "position_mm": [350, 100, 150], "orientation_quat": [1,0,0,0], ... },
    "retreat":  { "position_mm": [350, 100, 300], "orientation_quat": [1,0,0,0], ... }
  }
}
```

To add a new location: jog the robot arm to the position, read out TCP coordinates, add an entry. No code changes needed.

---

## Motion Primitives

Each primitive defines the motion template for a high-level action:

| Primitive | Skills executed |
| --- | --- |
| `pick(location)` | move_linear(approach) → gripper_move_to(open) → move_linear(interact) → gripper_grip_in() → move_linear(retreat) |
| `place(location)` | move_linear(approach) → move_linear(interact) → gripper_move_to(release) → move_linear(retreat) |
| `go_home(location)` | move_joint(home) |

---

## Project Structure

```text
backend/src/
  workspace/
    registry.py       — resolve_pose(location, pose) → skill params
    primitives.py     — pick(), place(), go_home()
    compiler.py       — compile_flow(task_plan) → FlowSchema
    test_pipeline.py  — run end-to-end without LLM
  data/workspace/
    workspace_registry.json  — calibrated positions (edit this per cell)
  flow/
    schemas.py        — FlowSchema, StepSchema, StateSchema
    executor.py       — state machine runner
    manager.py        — flow lifecycle
  skills/
    robot/            — move_linear, move_joint, gripper_*
    camera/           — get_bounding_box, get_label, quality_control
    io/               — set_digital_output, wait_digital_input
  api/
    routes/flows.py   — REST endpoints, /generate hook for LLM
frontend/
  src/                — React flow diagram editor + WebSocket monitor
```

---

## Testing Without the LLM

Simulate what the LLM would output and run the full pipeline:

```bash
cd backend/src
python -m workspace.test_pipeline
```

To also post the compiled flow to the live API and execute it:

```bash
python -m workspace.test_pipeline --send
```

---

## Running Locally

**Backend:**

```bash
cd backend
pip install -r requirements.txt
cd src
python main.py
# API available at http://localhost:8000
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev
# UI available at http://localhost:5173
```
