from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.database import get_db
from app.config import settings
from app.models.branch import Branch
from app.models.security import LoginAttempt
from app.models.user import User, UserRole
from app.schemas.auth import (
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
)
from app.services.audit_service import record_audit
from app.utils.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    require_role,
    verify_password,
)
from app.utils.time import utcnow

bearer_scheme = HTTPBearer(auto_error=False)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _lockout_remaining_seconds(attempt: Optional[LoginAttempt]) -> int:
    if attempt is None or attempt.locked_until is None:
        return 0
    remaining = (_aware(attempt.locked_until) - utcnow()).total_seconds()
    return max(0, int(remaining))


def display_name_from_bearer(
    credentials=Depends(bearer_scheme),
) -> Optional[str]:
    """FastAPI dependency: display-only name claim of the current access token."""
    if not credentials:
        return None
    try:
        payload = decode_token(credentials.credentials)
    except HTTPException:
        return None
    return payload.get("display_name") if isinstance(payload.get("display_name"), str) else None


router = APIRouter(prefix="/auth", tags=["Authentication"])
limiter = Limiter(key_func=get_remote_address)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate user with email and password and return access and refresh JWT tokens.
    Rate limited to 10 requests per minute to prevent credential stuffing.
    """
    client_ip = request.client.host if request.client else None
    email = body.email.lower().strip()

    # Temporary lockout is tracked per email for known *and* unknown accounts, so
    # the responses cannot be used to enumerate users.
    attempt = (
        db.query(LoginAttempt)
        .filter(LoginAttempt.email == email)
        .with_for_update()
        .first()
    )
    remaining = _lockout_remaining_seconds(attempt)
    if remaining > 0:
        record_audit(
            db,
            action="LOGIN_BLOCKED",
            resource=f"auth:{email}",
            result="failure",
            details="Account temporarily locked after repeated failures",
            ip_address=client_ip,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(remaining)},
        )

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(body.password, user.hashed_password):
        # Audit the attempt without ever storing the submitted password.
        if attempt is None:
            attempt = LoginAttempt(email=email, failed_count=0)
            db.add(attempt)
        attempt.failed_count = (attempt.failed_count or 0) + 1
        attempt.last_failed_at = utcnow()
        locked = attempt.failed_count >= settings.LOGIN_MAX_FAILED_ATTEMPTS
        if locked:
            attempt.locked_until = utcnow() + timedelta(
                minutes=settings.LOGIN_LOCKOUT_MINUTES
            )
        record_audit(
            db,
            action="LOGIN_LOCKED" if locked else "LOGIN_FAILED",
            resource=f"auth:{email}",
            result="failure",
            details=(
                f"Locked after {attempt.failed_count} failed attempts"
                if locked
                else "Invalid credentials"
            ),
            ip_address=client_ip,
        )
        db.commit()
        if locked:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
                headers={
                    "Retry-After": str(settings.LOGIN_LOCKOUT_MINUTES * 60)
                },
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        record_audit(
            db,
            action="LOGIN_FAILED",
            resource=f"auth:{email}",
            user=user,
            result="failure",
            details="Account deactivated",
            ip_address=client_ip,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated. Contact an administrator.",
        )

    user.last_login = utcnow()
    if attempt is not None:
        db.delete(attempt)
    record_audit(
        db,
        action="LOGIN_SUCCESS",
        resource=f"auth:{email}",
        user=user,
        ip_address=client_ip,
    )
    db.commit()

    # Display-only name supplied by the user at login; validated by Pydantic.
    # NEVER used for authentication or authorization - role comes from the DB.
    display_name = body.display_name

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "display_name": display_name,
    }
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
        email=user.email,
        full_name=user.full_name,
        display_name=display_name,
    )


@router.post("/logout")
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record the logout in the audit trail.

    Access tokens are stateless JWTs; the client discards them. Logging the event
    keeps the audit trail complete without pretending the token was revoked.
    """
    record_audit(
        db,
        action="LOGOUT",
        resource=f"auth:{current_user.email}",
        user=current_user,
        ip_address=request.client.host if request.client else None,
        commit=True,
    )
    return {"message": "Logged out."}


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(body: RefreshTokenRequest, db: Session = Depends(get_db)):
    """
    Exchange valid refresh token for a fresh access token.
    """
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found"
        )

    # Carry the display-only name across token refresh so it survives a page reload.
    display_name = payload.get("display_name")
    display_name = display_name if isinstance(display_name, str) else None

    token_data = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "display_name": display_name,
    }
    new_access_token = create_access_token(token_data)
    new_refresh_token = create_refresh_token(token_data)

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        role=user.role,
        email=user.email,
        full_name=user.full_name,
        display_name=display_name,
    )


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user: User = Depends(get_current_user),
    display_name: Optional[str] = Depends(display_name_from_bearer),
    db: Session = Depends(get_db),
):
    """
    Return identity and role of currently logged in user.
    display_name is the per-login display-only name carried in the JWT claim.
    """
    # Ensure branch relationship is available.
    db.refresh(current_user)
    profile = UserResponse.model_validate(current_user)
    profile.display_name = display_name
    profile.branch_id = current_user.branch_id
    profile.branch_name = current_user.branch.name if getattr(current_user, "branch", None) else None
    profile.branch_code = current_user.branch.code if getattr(current_user, "branch", None) else None
    return profile


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_new_user(
    body: UserCreate,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    """
    Create a new user account (Admin only). Non-admin users must be assigned a branch.
    """
    existing = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered"
        )

    if body.role not in UserRole.ALL:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Must be one of {UserRole.ALL}",
        )

    branch_id = body.branch_id
    if branch_id is not None:
        branch = db.query(Branch).filter(Branch.id == branch_id).first()
        if not branch or not branch.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Branch not found or inactive",
            )
    if body.role != UserRole.ADMIN and branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A branch_id is required for non-admin users",
        )

    user = User(
        email=body.email.lower().strip(),
        full_name=body.full_name.strip(),
        hashed_password=hash_password(body.password),
        role=body.role,
        is_active=True,
        branch_id=branch_id,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        action="USER_CREATED",
        resource=f"user:{user.email}",
        user=current_user,
        branch_id=user.branch_id,
        new={"email": user.email, "role": user.role, "branch_id": user.branch_id},
    )
    db.commit()
    db.refresh(user)
    return user
