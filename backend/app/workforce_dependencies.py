from typing import Annotated, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .permissions import has_permission
from .workforce_security import (
    SESSION_PURPOSE_AUTHENTICATED,
    request_session,
)


def get_workforce_user(
    request: Request,
    session: Annotated[Session, Depends(get_db)],
) -> User:
    auth_session = request_session(
        session, request, {SESSION_PURPOSE_AUTHENTICATED}
    )
    user = session.get(User, auth_session.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is unavailable.",
        )
    return user


def require_permission(permission_key: str) -> Callable:
    def check_permission(
        user: Annotated[User, Depends(get_workforce_user)],
        session: Annotated[Session, Depends(get_db)],
    ) -> User:
        if not has_permission(session, user.role_id, permission_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not allowed to perform this action.",
            )
        return user

    return check_permission
