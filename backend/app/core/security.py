from functools import lru_cache

import httpx
import jwt

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from jwt import PyJWKClient
from jwt.exceptions import (
    PyJWKClientConnectionError,
    PyJWKClientError,
    PyJWTError,
)

from pydantic import BaseModel

from app.core.config import settings


bearer_scheme = HTTPBearer(auto_error=False)


ASYMMETRIC_ALGORITHMS = {
    "ES256",
    "RS256",
    "EdDSA",
}


class UserIdentity(BaseModel):
    user_id: str
    email: str | None = None


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authentication_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication service is unavailable.",
    )


@lru_cache(maxsize=1)
def get_jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(
        url,
        cache_jwk_set=True,
        lifespan=300,
        timeout=5,
    )


def verify_asymmetric_token(
    token: str,
    algorithm: str,
) -> UserIdentity:

    jwks_url = settings.supabase_jwks_url
    issuer = settings.supabase_issuer

    if not jwks_url or not issuer:
        raise authentication_unavailable()

    jwks_client = get_jwks_client(jwks_url)

    signing_key = jwks_client.get_signing_key_from_jwt(
        token
    )

    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=[algorithm],
        audience=settings.jwt_audience,
        issuer=issuer,
        options={
            "require": [
                "exp",
                "sub",
                "iss",
                "aud",
            ]
        },
    )

    user_id = claims.get("sub")

    if not user_id:
        raise unauthorized()

    return UserIdentity(
        user_id=str(user_id),
        email=claims.get("email"),
    )


def verify_symmetric_token(
    token: str,
) -> UserIdentity:

    base_url = settings.supabase_base_url
    publishable_key = settings.supabase_publishable_key

    if not base_url or not publishable_key:
        raise authentication_unavailable()

    try:
        response = httpx.get(
            f"{base_url}/auth/v1/user",
            headers={
                "apikey": publishable_key,
                "Authorization": f"Bearer {token}",
            },
            timeout=5,
        )

    except httpx.RequestError:
        raise authentication_unavailable()

    if response.status_code in (401, 403):
        raise unauthorized()

    if response.status_code != 200:
        raise authentication_unavailable()

    try:
        user_data = response.json()

        user_id = user_data.get("id")

        if not user_id:
            raise unauthorized()

        return UserIdentity(
            user_id=str(user_id),
            email=user_data.get("email"),
        )

    except (ValueError, AttributeError):
        raise unauthorized()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
) -> UserIdentity:

    if credentials is None:
        raise unauthorized()

    token = credentials.credentials

    if not settings.supabase_base_url:
        raise authentication_unavailable()

    try:
        header = jwt.get_unverified_header(token)

        algorithm = header.get("alg")

        if algorithm in ASYMMETRIC_ALGORITHMS:

            try:
                return verify_asymmetric_token(
                    token,
                    algorithm,
                )

            except PyJWKClientConnectionError:
                raise authentication_unavailable()

            except (
                PyJWTError,
                PyJWKClientError,
                ValueError,
            ):
                raise unauthorized()

        if algorithm == "HS256":
            return verify_symmetric_token(token)

        raise unauthorized()

    except PyJWTError:
        raise unauthorized()