from fastapi import APIRouter, Request

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict[str, str | bool]:
    return {"status": "ok", "database_mock": request.app.state.store.is_mock}