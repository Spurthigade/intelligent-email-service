from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.auth.session import (
    AuthStatus,
    GoogleNotConfiguredError,
    SignInError,
)

router = APIRouter(prefix="/auth")


class AuthStatusResponse(BaseModel):
    status: AuthStatus


@router.get("/status")
async def get_status(deps: Deps) -> AuthStatusResponse:
    return AuthStatusResponse(status=await deps.auth.status())


@router.get("/login")
async def login(deps: Deps) -> RedirectResponse:
    try:
        return RedirectResponse(deps.auth.start_login())
    except GoogleNotConfiguredError as error:
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is not set up: add the OAuth client file "
            "(see README, 'Google sign-in setup').",
        ) from error


@router.post("/logout")
async def logout(deps: Deps) -> AuthStatusResponse:
    await deps.auth.sign_out()
    return AuthStatusResponse(status=await deps.auth.status())


@router.get("/callback")
async def callback(
    deps: Deps,
    state: str = "",
    code: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    try:
        if error or not code:
            raise SignInError(error or "missing_code")
        await deps.auth.complete_login(code=code, state=state)
    except SignInError as failure:
        query = urlencode({"auth_error": failure.code})
        return RedirectResponse(f"{deps.frontend_url}?{query}")
    return RedirectResponse(deps.frontend_url)
