from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.app.auth.dependencies import CurrentUser
from backend.app.models.schemas import ProviderSettingsUpdate
from backend.app.services.provider_settings_service import ProviderSettingsError

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/providers")
def get_provider_settings(request: Request, user: CurrentUser) -> dict[str, Any]:
    return request.app.state.provider_settings_service.overview(user.id)


@router.put("/providers")
def update_provider_settings(request: Request, payload: ProviderSettingsUpdate, user: CurrentUser) -> dict[str, Any]:
    try:
        return request.app.state.provider_settings_service.update(user.id, payload.model_dump(exclude_unset=True))
    except ProviderSettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
