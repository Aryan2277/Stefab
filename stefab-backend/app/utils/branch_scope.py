from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.branch import Branch
from app.models.user import User, UserRole
from app.utils.auth import get_current_user


@dataclass(frozen=True)
class BranchScope:
    """Server-derived branch scope for the current request."""

    user: User
    is_admin: bool
    # Effective branch filter: None means all branches (ADMIN only).
    branch_id: Optional[int]
    # PM's own branch id (always set for PM scope).
    own_branch_id: Optional[int]


def _resolve_branch(db: Session, branch_id: Optional[int]) -> Optional[Branch]:
    if branch_id is None:
        return None
    branch = db.query(Branch).filter(Branch.id == branch_id).first()
    if branch is None:
        # Do not leak existence details in restricted contexts; callers decide.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    return branch


def get_branch_scope(
    branch_id: Optional[int] = Query(None, description="Optional branch filter (ADMIN only)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BranchScope:
    """Resolve branch scope from the logged-in user.

    - ADMIN: company-wide by default; may optionally filter to a specific branch.
      Client-provided branch_id is accepted only for ADMIN filtering.
    - PRODUCTION_MANAGER: always scoped to their own branch. Any attempt to view
      or act on another branch is rejected without leaking counts/details.
    """
    role = (current_user.role or "").lower()
    is_admin = role == UserRole.ADMIN.lower()

    if is_admin:
        if branch_id is not None:
            _resolve_branch(db, branch_id)
        return BranchScope(
            user=current_user,
            is_admin=True,
            branch_id=branch_id,
            own_branch_id=current_user.branch_id,
        )

    # PRODUCTION_MANAGER (and any other non-admin operational role): own branch only.
    if not current_user.branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: no branch is assigned to this user.",
        )

    if branch_id is not None and branch_id != current_user.branch_id:
        # No count/detail leakage for cross-branch probing.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    return BranchScope(
        user=current_user,
        is_admin=False,
        branch_id=current_user.branch_id,
        own_branch_id=current_user.branch_id,
    )


def require_branch_for_write(
    scope: BranchScope = Depends(get_branch_scope),
) -> BranchScope:
    """Ensure a concrete branch context exists for write operations."""
    if scope.branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A branch context is required for this action.",
        )
    return scope


def enforce_same_branch(scope: BranchScope, target_branch_id: Optional[int]) -> None:
    """Guard access to a specific record's branch without leaking existence."""
    if target_branch_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if scope.is_admin:
        if scope.branch_id is not None and scope.branch_id != target_branch_id:
            # Admin explicitly filtered to a different branch.
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        return
    if scope.own_branch_id != target_branch_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")


def apply_scope(query, column, scope: BranchScope):
    """Apply branch filter to a SQLAlchemy query if scope is narrowed."""
    if scope.branch_id is not None:
        return query.filter(column == scope.branch_id)
    return query
