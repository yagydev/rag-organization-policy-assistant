import logging
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import settings

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedUser:
    user_id: str = "local-user"
    departments: frozenset[str] | None = frozenset()  # None: every department


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> AuthenticatedUser:
    if settings.open_access_active:
        return AuthenticatedUser(departments=None)
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    token = credentials.credentials.encode()

    if secrets.compare_digest(token, settings.api_secret_key.encode()):
        return AuthenticatedUser(departments=None)

    for code, departments in settings.access_codes.items():
        if secrets.compare_digest(token, code.encode()):
            return AuthenticatedUser(user_id="department-user", departments=departments)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid API key.",
    )
