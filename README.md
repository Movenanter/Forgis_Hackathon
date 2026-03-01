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

## Hackathon Demo

One prompt. Two arms. Automatic handover. Self-healing grip.

### The Prompt

```text
"move the object from A to D"
```

That is the entire input. No mention of the handover position, no mention of which arm to use, no retry logic.

### What Happens

```text
Cell layout (top view):

  [ A ]          [ B / C ]          [ D ]
  right arm       shared             left arm
  only            platform           only
  (T_ROB_R)      (reachable          (T_ROB_L)
                  by both)
```

#### Step 1 — LLM reasons about the layout

The system prompt tells the LLM the workspace rule: a single arm cannot span from a right-side position to a left-side position. The location descriptions say position B/C is "the only position accessible to both arms". The LLM reads this and — without being told — plans a two-arm transfer through the shared platform:

```json
[
  {"action": "pick",  "from": "right_A"},
  {"action": "place", "to":   "right_B"},
  {"action": "pick",  "from": "left_C"},
  {"action": "place", "to":   "left_D"}
]
```

Right arm: A → B (hand off).  Left arm: C → D (receive and deliver).

#### Step 2 — Self-healing grip at A

After the right arm grips at A, the system reads the gripper IO signal (`hand_ActualPosition`) to verify something was actually picked up. If the gripper position indicates it closed fully (nothing in the jaws), the arm automatically retreats and retries — no extra prompt, no human intervention. Once the signal confirms a successful grip, the transfer continues.

```text
pick(right_A)
  ├── approach
  ├── open gripper
  ├── interact (grasp)
  ├── read IO → position >= threshold?
  │     yes → continue
  │     no  → retreat → retry from approach  ←── self-healing loop
  └── retreat with object
```

#### Step 3 — Handover at B/C

Right arm places the object at the center platform (right_B) and retreats to home — clearing the workspace so the left arm can safely approach. Left arm then picks from left_C (same physical platform, approached from the other side) and places at D.

#### Step 4 — UI shows the high-level plan

The chat displays only the symbolic action plan, not the resolved joint angles:

```text
Pick from right_A → Place at right_B → Pick from left_C → Place at left_D
```

The full FlowSchema with every joint angle, gripper command, and retry state is generated and sent to the robot behind the scenes.

### What This Demonstrates

| Capability | How it is shown |
| --- | --- |
| Natural language to robot motion | Single sentence drives the full sequence |
| LLM spatial reasoning | Implicit handover deduced from location descriptions |
| Dual-arm coordination | Right arm and left arm collaborate without hard-coded rules |
| Self-healing / resilience | Grip verification + automatic retry at pick position |
| Clean separation of concerns | LLM never touches joint angles; registry is the only calibration file |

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
