from datetime import datetime, timezone
from typing import Any, Type

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from .dependencies import get_current_user, record_activity
from .schemas import CustomerIn, DealIn, LeadIn, MeetingIn, TaskIn
from .storage import ACTIVITY_LOG, RECORDS, USERS, make_id


RESOURCE_MODELS: dict[str, tuple[str, Type[BaseModel]]] = {
    "customers": ("cus", CustomerIn),
    "leads": ("lead", LeadIn),
    "deals": ("deal", DealIn),
    "tasks": ("task", TaskIn),
    "meetings": ("meet", MeetingIn),
}


def _visible(record: dict[str, Any], resource: str, user: dict[str, Any]) -> bool:
    if user["role"] == "Administrator":
        return True
    if resource == "meetings":
        return (
            user["id"] == record.get("organizer_id")
            or user["id"] in record.get("participants", [])
        )
    return user["id"] == record.get("assigned_to")


def _employee_assignment(record: dict[str, Any], resource: str, user: dict[str, Any]) -> None:
    if user["role"] == "Administrator":
        if resource == "meetings":
            organizer = record.get("organizer_id")
            if organizer not in USERS or not USERS[organizer]["active"]:
                raise HTTPException(status_code=422, detail="Meeting organizer does not exist.")
            if any(
                participant not in USERS or not USERS[participant]["active"]
                for participant in record.get("participants", [])
            ):
                raise HTTPException(status_code=422, detail="A meeting participant does not exist.")
        else:
            assigned = record.get("assigned_to")
            if assigned is not None and (
                assigned not in USERS
                or not USERS[assigned]["active"]
                or USERS[assigned]["role"] != "Employee"
            ):
                raise HTTPException(status_code=422, detail="Assigned employee does not exist.")
        return

    if resource == "meetings":
        record["organizer_id"] = user["id"]
        record["participants"] = list(dict.fromkeys([*record.get("participants", []), user["id"]]))
        if any(participant not in USERS for participant in record["participants"]):
            raise HTTPException(status_code=422, detail="A meeting participant does not exist.")
    else:
        requested = record.get("assigned_to")
        if requested not in (None, user["id"]):
            raise HTTPException(status_code=403, detail="You can only assign records to yourself.")
        record["assigned_to"] = user["id"]


def make_crud_router(resource: str) -> APIRouter:
    prefix, model = RESOURCE_MODELS[resource]
    router = APIRouter(prefix=f"/api/{resource}", tags=[resource.title()])

    @router.get("")
    def list_records(
        user: dict = Depends(get_current_user),
        search: str = "",
        status_filter: str = Query(default="", alias="status"),
        sort_by: str = "created_at",
        sort_dir: str = "desc",
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=10, ge=1, le=100),
    ) -> dict[str, Any]:
        items = [
            dict(record)
            for record in RECORDS[resource].values()
            if _visible(record, resource, user)
        ]
        term = search.strip().casefold()
        if term:
            items = [
                item
                for item in items
                if term in " ".join(str(value) for value in item.values()).casefold()
            ]
        if status_filter:
            status_key = "stage" if resource == "deals" else "status"
            items = [
                item for item in items if item.get(status_key) == status_filter
            ]
        if resource == "meetings":
            allowed_sort = {"title", "starts_at", "status", "created_at"}
        elif resource == "deals":
            allowed_sort = {"title", "company", "value", "stage", "expected_close", "created_at"}
        else:
            allowed_sort = {"name", "company", "title", "status", "priority", "deadline", "created_at"}
        if sort_by not in allowed_sort:
            sort_by = "created_at"
        items.sort(
            key=lambda item: item.get(sort_by) or "",
            reverse=sort_dir.lower() != "asc",
        )
        total = len(items)
        start = (page - 1) * page_size
        return {
            "items": items[start : start + page_size],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create_record(payload: model, user: dict = Depends(get_current_user)) -> dict[str, Any]:
        record = payload.model_dump(mode="json")
        _employee_assignment(record, resource, user)
        record_id = make_id(prefix)
        record.update(
            {
                "id": record_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        RECORDS[resource][record_id] = record
        label = record.get("title") or record.get("name")
        record_activity(user, "created", resource, record_id, f"Created {resource[:-1]}: {label}")
        return dict(record)

    @router.get("/{record_id}")
    def get_record(record_id: str, user: dict = Depends(get_current_user)) -> dict[str, Any]:
        record = RECORDS[resource].get(record_id)
        if not record or not _visible(record, resource, user):
            raise HTTPException(status_code=404, detail="Record not found.")
        return dict(record)

    if resource == "customers":
        @router.get("/{record_id}/activity")
        def customer_activity(
            record_id: str, user: dict = Depends(get_current_user)
        ) -> list[dict[str, Any]]:
            customer = RECORDS[resource].get(record_id)
            if not customer or not _visible(customer, resource, user):
                raise HTTPException(status_code=404, detail="Record not found.")
            users_by_id = {candidate["id"]: candidate["name"] for candidate in USERS.values()}
            return [
                {
                    **event,
                    "actor": users_by_id.get(event["actor_id"], "Former user"),
                }
                for event in ACTIVITY_LOG
                if event["resource"] == "customers" and event["record_id"] == record_id
            ][:50]

    @router.put("/{record_id}")
    def update_record(
        record_id: str, payload: model, user: dict = Depends(get_current_user)
    ) -> dict[str, Any]:
        existing = RECORDS[resource].get(record_id)
        if not existing or not _visible(existing, resource, user):
            raise HTTPException(status_code=404, detail="Record not found.")
        record = payload.model_dump(mode="json")
        _employee_assignment(record, resource, user)
        record.update(id=record_id, created_at=existing["created_at"])
        RECORDS[resource][record_id] = record
        label = record.get("title") or record.get("name")
        record_activity(user, "updated", resource, record_id, f"Updated {resource[:-1]}: {label}")
        return dict(record)

    @router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_record(record_id: str, user: dict = Depends(get_current_user)) -> None:
        existing = RECORDS[resource].get(record_id)
        if not existing or not _visible(existing, resource, user):
            raise HTTPException(status_code=404, detail="Record not found.")
        if user["role"] != "Administrator" and resource in {"customers", "meetings"}:
            raise HTTPException(status_code=403, detail="Administrator access required to delete this record.")
        del RECORDS[resource][record_id]
        label = existing.get("title") or existing.get("name")
        record_activity(user, "deleted", resource, record_id, f"Deleted {resource[:-1]}: {label}")

    return router
