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

## Safety

These commands execute real robot motion and gripper actions.
Verify tool/workobject, reachable poses, and collision clearance before running.

## Reference

For a fuller RWS/RAPID example (send RAPID + read log), see:
https://github.com/jstyrud/BETR-XP-LLM/blob/main/rws_py/demos/demo2_send_rapid_and_get_log.py
