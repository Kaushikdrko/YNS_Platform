"""Refuse a Terraform plan that does more than a scaling test should (item 13).

infra/scaling/common.sh pipes ``terraform show -json PLAN`` into this before it applies
a plan that nobody reads. It exits 0 only if the plan is for staging and changes nothing
but the settings of the worker, the queues and what watches them.
"""

import json
import sys
from typing import Any

from scripts.staging_seed import PROJECT

MAY_CHANGE = (
    "google_cloud_run_v2_service.worker",
    "google_cloud_tasks_queue.scoring",
    "google_cloud_tasks_queue.reports[0]",
    "google_cloud_scheduler_job.sweep",
    "google_monitoring_alert_policy.worker_failures",
    "google_monitoring_alert_policy.queue_not_draining",
)
# Test 6 needs it once. A deleted queue's name can't be used again for 3 days.
MAY_CREATE = ("google_cloud_tasks_queue.reports[0]",)


def _keeps_gemini_fake(worker: dict[str, Any]) -> bool:
    try:
        env = {one["name"]: one.get("value") for one in worker["template"][0]["containers"][0]["env"]}
    except (IndexError, KeyError, TypeError):
        return False
    return env.get("FAKE_GEMINI") == "true" and env.get("GEMINI_MODEL") == "simulated"


def problems(plan: dict[str, Any]) -> list[str]:
    project = plan.get("variables", {}).get("project_id", {}).get("value")
    found = [] if project == PROJECT else [f"The plan is for {project}, not {PROJECT}."]
    if plan.get("errored"):
        found.append("The plan has errors.")
    for change in plan.get("resource_changes", []):
        actions, address = change["change"]["actions"], change["address"]
        if actions in (["no-op"], ["read"]):
            continue
        if not (
            (actions == ["update"] and address in MAY_CHANGE)
            or (actions == ["create"] and address in MAY_CREATE)
        ):
            found.append(f"It would {' and '.join(actions)} {address}.")
        if address == MAY_CHANGE[0] and not _keeps_gemini_fake(change["change"].get("after") or {}):
            found.append("The worker would not use the fake Gemini.")
    return found


def main() -> None:
    try:
        plan = json.load(sys.stdin)
    except ValueError:
        sys.exit("Stopped: the plan could not be read.")
    if found := problems(plan):
        sys.exit("Stopped before applying anything.\n" + "\n".join(found))
    changed = [c["address"] for c in plan.get("resource_changes", []) if c["change"]["actions"] not in (["no-op"], ["read"])]
    print(f"Plan checked: {', '.join(changed) or 'no changes'}")


if __name__ == "__main__":
    main()
