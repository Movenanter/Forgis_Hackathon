## ABB Integration Notes

This repo contains real ABB checks (RWS + RAPID), not mocks.

Use this file as a quick guide for:
- running the standalone dual-arm RWS script
- running prebuilt ABB flow templates under `backend/src/data/flow`

## Run Standalone Dual-Arm Check (Docker Backend)

From repo root:

```bash
docker compose up -d backend
docker compose exec backend bash -lc "source /opt/ros/humble/setup.bash && cd /app && uv run python src/test_abb_dual_arm_rws.py"
```

What this script does:
- connects to ABB RWS
- sends RAPID for left (`T_ROB_L`) and right (`T_ROB_R`) tasks
- executes robot motion directly

## ABB Flow Template Examples (`backend/src/data/flow`)

Available templates:
- `abb_test_move_flow.json`: mixed test flow (both-arm style joint moves + one linear move)
- `abb_left_move_flow.json`: left arm pose catalog (`task_name: T_ROB_L`)
- `abb_right_move_flow.json`: right arm pose catalog (`task_name: T_ROB_R`)
- `abb_gripper_skill_test_flow.json`: right then left gripper skill sequence (`gripper_init`, `gripper_move_to`, `gripper_grip_in`)

Each file defines a flow id used by the API:
- `abb_test_move_flow`
- `abb_left_move_flow`
- `abb_right_move_flow`
- `abb_gripper_skill_test_flow`

## Run a Flow Template via API

Backend API base: `http://localhost:8000/api/flows`

List flows:

```bash
curl http://localhost:8000/api/flows
```

Start a flow directly by id:

```bash
curl -X POST http://localhost:8000/api/flows/abb_right_move_flow/start -H "Content-Type: application/json" -d "{}"
```

Generate a frontend-format flow from a specific template id:

```bash
curl -X POST http://localhost:8000/api/flows/generate -H "Content-Type: application/json" -d "{\"prompt\":\"run right arm demo\",\"flow_id\":\"abb_right_move_flow\"}"
```

Flow control endpoints:
- pause: `POST /api/flows/pause`
- resume: `POST /api/flows/resume`
- finish: `POST /api/flows/finish`
- abort: `POST /api/flows/abort`

## Quick Checks

- Backend status: `docker compose ps` (`forgis-backend` should be `Up`)
- Backend logs: `docker compose logs -f backend`
- ABB connection params: `robot_ip`, `robot_port`, `robot_user`, `robot_password`
- ABB task names in flows/scripts should match your controller (`T_ROB_L`, `T_ROB_R`)

## Deterministic Module Cleanup Workflow

Use these commands when you want the same RAPID module names to be reused every run and avoid stale module buildup.

1. **Cleanup both tasks before a run**

```bash
docker compose exec backend bash -lc "source /opt/ros/humble/setup.bash && cd /app/src && python -m workspace.clean_modules --ip $ROBOT_IP --port $ROBOT_PORT --user \"$ROBOT_USER\" --password \"$ROBOT_PASSWORD\" --rw-version 6"
```

2. **Cleanup one task only (optional)**

```bash
docker compose exec backend bash -lc "source /opt/ros/humble/setup.bash && cd /app/src && python -m workspace.clean_modules --task T_ROB_R --ip $ROBOT_IP --port $ROBOT_PORT --user \"$ROBOT_USER\" --password \"$ROBOT_PASSWORD\" --rw-version 6"
```

3. **Start gripper flow test**

```bash
curl -X POST http://localhost:8000/api/flows/abb_gripper_skill_test_flow/start -H "Content-Type: application/json" -d "{}"
```

4. **Confirm deterministic behavior in logs**

```bash
docker compose logs -f backend
```

Expected: gripper commands run with stable single-module naming (`GripperModule`, `g_*_proc`) and unload behavior is logged per attempt.

## Troubleshooting RWS Mode/Auth Mismatch

If cleanup fails with login timeout or authentication errors:

- Verify you are using the same connection profile as runtime (`rw_version=6`, port `80`, same ABB user/password).
- Retry cleanup with explicit flags:

```bash
python -m workspace.clean_modules --ip 192.168.125.1 --port 80 --user "Default User" --password "robotics" --rw-version 6
```

- If your controller uses a different RobotWare profile, override only `--rw-version` first and keep credentials unchanged.
- Confirm controller/network preconditions: ethernet connected, reachable IP, controller in `AUTO` when executing motion/gripper flow.

## Troubleshooting SYS_CTRL_E_EXEC_STATE

If backend logs show `SYS_CTRL_E_EXEC_STATE` (`Operation is illegal in current execution state`), the controller usually received a RAPID start while still transitioning from a previous start/stop.

- Ensure flow steps run with `stop_before=true` for gripper test templates (now default in provided test flows).
- Avoid launching overlapping flow starts from UI/API while a flow is active.
- If this appears after code changes, restart backend to load latest ABB execution-state guard logic:

```bash
docker compose restart backend
```

## Required Environment Variables

Set these in `.env` (used by `docker-compose.yml`) before running live ABB commands:

- `ROBOT_IP` (controller IP, default `127.0.0.1`)
- `ROBOT_PORT` (default `80`)
- `ROBOT_USER` (default `Default User`)
- `ROBOT_PASSWORD` (no default; set explicitly for real controller)
- `ROBOT_MECH_UNIT` (default `ROB_1`)
- `ABB_DI_SIGNAL_PREFIX` / `ABB_DO_SIGNAL_PREFIX` (defaults `di_` / `do_`)
- `ABB_STATE_CACHE_TTL_SEC` (default `0.5`)

If `ROBOT_PASSWORD` is unset, ABB commands will fail fast with a clear credentials error.

## ABB Smoke Test Checklist

Run these checks in order to validate RWS + RAPID integration safely:

1. **Controller Preconditions**
   - Controller in `AUTO`
   - Safety chain closed and motors can be turned on
   - Correct task names available (`T_ROB_L`, `T_ROB_R`)
2. **Backend Health**
   - `curl http://localhost:8000/health`
   - `robot_connected` should become `true` after ABB connectivity is valid
3. **State Endpoint**
   - `curl http://localhost:8000/api/robot/state`
   - Verify `controller_state`, `operation_mode`, `rapid_running`, `joints_deg`
4. **Single Joint Move**
   - Start `abb_right_move_flow` and confirm one `MoveAbsJ` executes
   - Confirm backend logs include RAPID module/proc and elapsed time
5. **Single Linear Move**
   - Start a flow step using `move_linear`
   - Confirm target pose executes and no RAPID error is reported
6. **Single Gripper Command**
   - Run `abb_gripper_skill_test_flow`
   - Confirm `g_init`, `g_MoveTo`, `g_GripIn` execute on expected task
7. **Failure Logging Check**
   - Intentionally send unreachable joints or wrong task
   - Confirm API/logs expose deterministic ABB failure context (`controller_state`, `op_mode`, RAPID status)

## Safety

These commands execute real robot motion and gripper actions.
Verify tool/workobject, reachable poses, and collision clearance before running.

## Reference

For a fuller RWS/RAPID example (send RAPID + read log), see:
https://github.com/jstyrud/BETR-XP-LLM/blob/main/rws_py/demos/demo2_send_rapid_and_get_log.py
