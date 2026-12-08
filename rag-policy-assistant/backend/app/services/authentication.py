import logging
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

security = HTTPBearer()

TENANT_ID = settings.azure_ad_tenant_id
CLIENT_ID = settings.azure_ad_client_id
AUDIENCE = settings.azure_ad_audience

ISSUERS = [
    f"https://login.microsoftonline.com/{TENANT_ID}/v2.0",
    f"https://sts.windows.net/{TENANT_ID}/",
]
JWKS_URL = (
    f"https://login.microsoftonline.com/"
    f"{TENANT_ID}/discovery/v2.0/keys"
)

REQUIRED_SCOPE = "access_as_user"

jwks_client = PyJWKClient(JWKS_URL)


@dataclass
class AuthenticatedUser:
    user_id: str
    name: str | None = None
    email: str | None = None


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> AuthenticatedUser:
    token = credentials.credentials

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=AUDIENCE,
            issuer=ISSUERS,
        )

        scopes = payload.get("scp", "").split()

        if REQUIRED_SCOPE not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Required API scope is missing.",
            )

        user_id = payload.get("oid")

        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User identity is missing from the token.",
            )

        return AuthenticatedUser(
            user_id=user_id,
            name=payload.get("name"),
            email=payload.get("preferred_username"),
        )

    except HTTPException:
        raise

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
        )

    except jwt.InvalidTokenError as exc:
        logger.warning(
            "Microsoft Entra token validation failed: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
        )

    except Exception as exc:
        logger.exception(
            "Unexpected error while validating access token: %s",
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to validate access token.",
        )
