"""Temporary diagnostic: invoke the solve endpoint logic in-process to capture the real traceback."""
import traceback

from app.api.solve import run_solver
from app.auth.models import build_user_profile, get_demo_user

user = build_user_profile(get_demo_user("admin"))
print(f"[diag] user={user.display_name} role={user.role}")

try:
    result = run_solver(
        planning_week_start=None,
        max_time_seconds=10,
        planning_days=7,
        trigger="REOPTIMIZE",
        current_user=user,
    )
    print("[diag] SOLVE OK")
    if isinstance(result, dict):
        print("[diag] status:", result.get("status"))
        print("[diag] blocks:", len(result.get("planned_blocks", [])))
        print("[diag] run_id:", result.get("run_id"))
    else:
        print("[diag] result type:", type(result))
except Exception:
    print("[diag] EXCEPTION RAISED:")
    traceback.print_exc()
