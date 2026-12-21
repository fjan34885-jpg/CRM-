import csv
import io
from collections import Counter
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from .crud import _visible
from .dependencies import get_current_user
from .storage import ACTIVITY_LOG, RECORDS, USERS


router = APIRouter(prefix="/api", tags=["Reports and notifications"])
EXPORTABLE = {"customers", "leads", "deals", "tasks", "meetings"}


@router.get("/reports/summary")
def report_summary(
    user: Annotated[dict, Depends(get_current_user)],
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Start date must be on or before end date.")

    def in_date_range(item: dict) -> bool:
        created_at = item.get("created_at")
        if not created_at:
            return True
        record_date = datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
        return (start_date is None or record_date >= start_date) and (
            end_date is None or record_date <= end_date
        )

    records = {
        resource: [
            item
            for item in store.values()
            if _visible(item, resource, user) and in_date_range(item)
        ]
        for resource, store in RECORDS.items()
    }
    deal_stages = Counter(deal["stage"] for deal in records["deals"])
    lead_statuses = Counter(lead["status"] for lead in records["leads"])
    return {
        "customers": len(records["customers"]),
        "leads": len(records["leads"]),
        "deals": len(records["deals"]),
        "tasks": len(records["tasks"]),
        "meetings": len(records["meetings"]),
        "deal_value": sum(deal["value"] for deal in records["deals"]),
        "won_value": sum(
            deal["value"] for deal in records["deals"] if deal["stage"] == "Won"
        ),
        "lead_statuses": dict(lead_statuses),
        "deal_stages": dict(deal_stages),
        "employee_activity": [
            {
                "name": employee["name"],
                "tasks": sum(
                    1 for task in records["tasks"] if task.get("assigned_to") == employee["id"]
                ),
                "deals": sum(
                    1 for deal in records["deals"] if deal.get("assigned_to") == employee["id"]
                ),
            }
            for employee in USERS.values()
            if employee["role"] == "Employee"
            and (
                user["role"] == "Administrator"
                or employee["id"] == user["id"]
            )
        ],
    }


@router.get("/reports/export/{resource}")
def export_csv(
    resource: str,
    user: Annotated[dict, Depends(get_current_user)],
) -> StreamingResponse:
    if resource not in EXPORTABLE:
        raise HTTPException(status_code=404, detail="Export type not found.")
    if user["role"] != "Administrator" and resource not in {
        "tasks",
        "meetings",
        "leads",
        "deals",
        "customers",
    }:
        raise HTTPException(status_code=403, detail="You cannot export this data.")
    rows = [
        item for item in RECORDS[resource].values() if _visible(item, resource, user)
    ]
    headers = sorted({key for row in rows for key in row if key != "id"})
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=["id", *headers], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="deepvision-{resource}.csv"'},
    )


@router.get("/notifications")
def notifications(user: Annotated[dict, Depends(get_current_user)]) -> list[dict]:
    from .storage import SETTINGS

    if not SETTINGS["reminders_enabled"]:
        return []
    messages: list[dict] = []
    for task in RECORDS["tasks"].values():
        if task.get("assigned_to") == user["id"] and task["status"] != "Completed":
            messages.append(
                {
                    "id": f"task-{task['id']}",
                    "title": "Task reminder",
                    "message": task["title"],
                    "date": task["deadline"],
                    "kind": "task",
                }
            )
    for meeting in RECORDS["meetings"].values():
        if (
            meeting["status"] == "Scheduled"
            and (
                meeting.get("organizer_id") == user["id"]
                or user["id"] in meeting.get("participants", [])
            )
        ):
            messages.append(
                {
                    "id": f"meeting-{meeting['id']}",
                    "title": "Upcoming meeting",
                    "message": meeting["title"],
                    "date": meeting["starts_at"],
                    "kind": "meeting",
                }
            )
    return sorted(messages, key=lambda item: item["date"])[:20]


@router.get("/activity")
def activity_log(user: Annotated[dict, Depends(get_current_user)]) -> list[dict]:
    if user["role"] != "Administrator":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    users = {candidate["id"]: candidate["name"] for candidate in USERS.values()}
    return [
        {
            **event,
            "actor": users.get(event["actor_id"], "Former user"),
        }
        for event in ACTIVITY_LOG[:100]
    ]
