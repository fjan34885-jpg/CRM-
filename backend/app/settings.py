from typing import Annotated

from fastapi import APIRouter, Depends

from .dependencies import record_activity, require_admin
from .schemas import SettingsUpdate
from .storage import SETTINGS


router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("")
def get_settings(admin: Annotated[dict, Depends(require_admin)]) -> dict:
    return dict(SETTINGS)


@router.put("")
def update_settings(
    payload: SettingsUpdate, admin: Annotated[dict, Depends(require_admin)]
) -> dict:
    SETTINGS.update(payload.model_dump())
    record_activity(admin, "updated", "settings", "organization", "Updated organization settings")
    return dict(SETTINGS)
