"""
Authentication API Endpoints

Handles login, registration, token refresh, logout, and user profile.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.user import (
    PasswordPolicyResponse,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
)
from app.services.auth_service import (
    AccountLockedError,
    AuthenticationError,
    AuthService,
    DuplicateEmailError,
    PasswordPolicyError,
)

from .deps import get_current_user

limiter = Limiter(key_func=get_remote_address)

router = APIRouter()


@router.get("/status")
async def auth_status() -> dict:
    """Return whether authentication is enabled."""
    return {"enabled": settings.AUTH_ENABLED}


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    Authenticate with email and password.

    Uses OAuth2 form format (username field = email).
    Returns access and refresh tokens.
    """
    service = AuthService(db)
    ip = request.client.host if request and request.client else None
    ua = request.headers.get("user-agent") if request else None

    try:
        _user, tokens = service.authenticate(
            email=form_data.username,
            password=form_data.password,
            ip_address=ip,
            user_agent=ua,
        )
        return tokens
    except AccountLockedError as e:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=str(e),
        )
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("10/minute")
async def register(
    request: Request,
    user_data: UserCreate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """
    Register a new user account.

    Password must meet the security policy requirements.
    """
    service = AuthService(db)

    try:
        user = service.register(
            email=user_data.email,
            password=user_data.password,
            full_name=user_data.full_name,
        )
        return UserResponse.model_validate(user)
    except PasswordPolicyError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": "Password does not meet policy requirements", "errors": e.errors},
        )
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    body: TokenRefreshRequest,
    request: Request = None,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    Refresh an expired access token.

    Requires a valid refresh token. The old refresh token is revoked
    and a new token pair is returned (token rotation).
    """
    service = AuthService(db)
    ip = request.client.host if request and request.client else None
    ua = request.headers.get("user-agent") if request else None

    try:
        return service.refresh_tokens(
            refresh_token_str=body.refresh_token,
            ip_address=ip,
            user_agent=ua,
        )
    except AuthenticationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.post("/logout")
async def logout(
    request: Request,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """
    Logout and revoke the current access token.

    Adds the token JTI to the Redis blacklist and revokes refresh tokens.
    """
    # Extract raw token from Authorization header
    auth_header = request.headers.get("authorization", "")
    raw_token = auth_header.removeprefix("Bearer ") if auth_header.startswith("Bearer ") else ""

    service = AuthService(db)
    service.logout(raw_token)

    return {"message": "Successfully logged out"}


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user=Depends(get_current_user),
) -> UserResponse:
    """Get the current authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.get("/password-policy", response_model=PasswordPolicyResponse)
async def get_password_policy() -> PasswordPolicyResponse:
    """
    Get the current password policy requirements.

    This is a public endpoint to allow the frontend to display
    password requirements during registration.
    """
    return PasswordPolicyResponse(
        min_length=settings.PASSWORD_MIN_LENGTH,
        require_uppercase=settings.PASSWORD_REQUIRE_UPPERCASE,
        require_lowercase=settings.PASSWORD_REQUIRE_LOWERCASE,
        require_digit=settings.PASSWORD_REQUIRE_DIGIT,
        require_special=settings.PASSWORD_REQUIRE_SPECIAL,
    )
