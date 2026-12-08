from backend.app.services.authentication import AuthenticatedUser


def check_document_access(
    user: AuthenticatedUser,
    access_level: str | None,
) -> bool:
    """Return True if the user is allowed to see a document at the given access level."""
    if access_level is None:
        return True

    access_level = access_level.lower()

    if access_level in ("public", "internal use"):
        return True

    return False
