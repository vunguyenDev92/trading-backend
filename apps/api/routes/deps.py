"""Auth/container dependencies shared by every ``apps/api/routes`` module."""

from __future__ import annotations

import secrets
from typing import Annotated, cast

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from apps.api.errors import ApiError
from trading_backend.bootstrap import AppContainer

bearer_scheme = HTTPBearer(auto_error=False)


def container(request: Request) -> AppContainer:
    return cast(AppContainer, request.app.state.container)


async def require_bearer_token(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(bearer_scheme),
    ],
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message="a bearer token is required",
        )

    presented = credentials.credentials.strip()
    accepted = container(request).settings.auth.tokens
    # Fails closed: with no configured token nothing is accepted. Comparison is
    # constant time so a rejected token leaks no prefix information.
    if not presented or not any(
        secrets.compare_digest(presented, candidate) for candidate in accepted
    ):
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message="the bearer token was rejected",
        )
    return presented


BearerToken = Annotated[str, Depends(require_bearer_token)]
