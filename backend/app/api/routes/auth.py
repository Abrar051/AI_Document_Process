from fastapi import APIRouter, HTTPException, Request, Response

from backend.app.auth.dependencies import CurrentUser
from backend.app.auth.service import InvalidCredentialsError, UsernameTakenError
from backend.app.config import Settings
from backend.app.models.schemas import AuthCredentials

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(payload: AuthCredentials, request: Request, response: Response) -> dict[str, str]:
    try:
        user, token = request.app.state.auth_service.register(
            payload.username,
            payload.password,
            request.headers.get("user-agent"),
        )
    except UsernameTakenError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _set_session_cookie(response, request.app.state.settings, token)
    return user.as_public()


@router.post("/login")
def login(payload: AuthCredentials, request: Request, response: Response) -> dict[str, str]:
    try:
        user, token = request.app.state.auth_service.login(
            payload.username,
            payload.password,
            request.headers.get("user-agent"),
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    _set_session_cookie(response, request.app.state.settings, token)
    return user.as_public()


@router.get("/me")
def me(user: CurrentUser) -> dict[str, str]:
    return user.as_public()


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    settings = request.app.state.settings
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        request.app.state.auth_service.logout(token)
    _clear_session_cookie(response, settings)


def _set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
