"""``plan_update``: the agent's short plan for its task, shown live to the owner as a checklist
(services/task_plan.py). It only changes moloko's own view — never the task's status, files or
anything outside — so it needs no approval and every agent may use it (``ALWAYS_ALLOWED``)."""

from __future__ import annotations

from typing import Any

from app.services import task_plan
from app.tools.base import (
    BaseTool,
    OperationInfo,
    ToolCategory,
    ToolContext,
    ToolOutput,
    object_schema,
    string_prop,
)


class PlanUpdate(BaseTool):
    name = "plan_update"
    title = "Update the task plan"
    description = (
        "Show the owner your plan for this task as a short checklist and keep it current: "
        "send the whole list each time, each item with status pending, in_progress or done. "
        "Use it for work with several steps; mark one item in_progress at a time."
    )
    group = "plan"
    category = ToolCategory.READ
    input_schema = object_schema(
        {
            "items": {
                "type": "array",
                "maxItems": task_plan.MAX_ITEMS,
                "items": object_schema(
                    {
                        "text": string_prop("One step", minLength=1, maxLength=task_plan.MAX_TEXT),
                        "status": {"type": "string", "enum": list(task_plan.STATUSES)},
                    },
                    ["text", "status"],
                ),
            }
        },
        ["items"],
    )

    def describe(self, args: dict[str, Any]) -> OperationInfo:
        return OperationInfo(
            summary=f"Update the task plan ({len(args.get('items') or [])} items)",
            consequences="Only the checklist on the task page changes.",
        )

    async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolOutput:
        items = task_plan.clamp((i["text"], i["status"]) for i in args["items"])
        await task_plan.save_checklist(ctx.sessionmaker, ctx.task_id, items)
        done = sum(i["status"] == "done" for i in items)
        return ToolOutput(f"Plan saved: {done}/{len(items)} done.")


PLAN_TOOLS = (PlanUpdate(),)
