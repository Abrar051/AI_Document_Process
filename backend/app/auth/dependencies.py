from typing import Annotated

from fastapi import Depends, HTTPException, Request

from backend.app.auth.models import AuthUser


def get_current_user(request: Request) -> AuthUser:
    settings = request.app.state.settings
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Session"},
        )
    user = request.app.state.auth_service.authenticate(token)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Session"},
        )
    return user


CurrentUser = Annotated[AuthUser, Depends(get_current_user)]
