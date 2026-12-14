from typing import Any

from fastapi import APIRouter, Request

from backend.app.auth.dependencies import CurrentUser
from backend.app.models.schemas import SemanticSearchRequest
from backend.app.search.semantic import semantic_search

router = APIRouter(prefix="/search", tags=["search"])


@router.post("/semantic")
def search_semantic(request: Request, search: SemanticSearchRequest, user: CurrentUser) -> list[dict[str, Any]]:
    results = semantic_search(
        request.app.state.repository,
        user.id,
        search.query,
        limit=search.limit,
        candidate_limit=request.app.state.settings.semantic_search_limit,
    )
    return [request.app.state.serialize_record(record) for record in results]