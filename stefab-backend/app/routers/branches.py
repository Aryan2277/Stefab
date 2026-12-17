from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.branch import Branch
from app.models.user import User, UserRole
from app.schemas.branch import BranchCreate, BranchResponse, BranchUpdate, UserBranchAssignment
from app.schemas.auth import UserResponse
from app.services.audit_service import record_audit
from app.utils.auth import require_role

router = APIRouter(prefix="/branches", tags=["Branches"])


@router.get("", response_model=List[BranchResponse])
def list_branches(
    include_inactive: bool = Query(False),
    current_user: User = Depends(require_role([UserRole.ADMIN, UserRole.PRODUCTION_MANAGER])),
    db: Session = Depends(get_db),
):
    """List branches. ADMIN sees all (optionally inactive); PM sees active branches for context."""
    query = db.query(Branch)
    if (current_user.role or "").lower() != UserRole.ADMIN.lower() or not include_inactive:
        query = query.filter(Branch.is_active == True)  # noqa: E712
    return query.order_by(Branch.name.asc()).all()


@router.post("", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
def create_branch(
    body: BranchCreate,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    code = body.code.strip().upper()
    existing = db.query(Branch).filter(Branch.code == code).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Branch code already exists.")
    branch = Branch(
        name=body.name.strip(),
        location=body.location.strip(),
        code=code,
        is_active=body.is_active,
    )
    db.add(branch)
    db.flush()
    record_audit(
        db,
        action="BRANCH_CREATED",
        resource=f"branch:{branch.code}",
        user=current_user,
        branch_id=branch.id,
        new={"code": branch.code, "name": branch.name, "location": branch.location},
    )
    db.commit()
    db.refresh(branch)
    return branch


@router.put("/{branch_id}", response_model=BranchResponse)
def update_branch(
    branch_id: int,
    body: BranchUpdate,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    branch = db.query(Branch).filter(Branch.id == branch_id).first()
    if not branch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found.")
    if body.code is not None:
        code = body.code.strip().upper()
        dup = db.query(Branch).filter(Branch.code == code, Branch.id != branch_id).first()
        if dup:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Branch code already exists.")
        branch.code = code
    if body.name is not None:
        branch.name = body.name.strip()
    if body.location is not None:
        branch.location = body.location.strip()
    if body.is_active is not None:
        # Branches are deactivated, never deleted.
        branch.is_active = body.is_active
    record_audit(
        db,
        action="BRANCH_UPDATED",
        resource=f"branch:{branch.code}",
        user=current_user,
        branch_id=branch.id,
        new={
            "code": branch.code,
            "name": branch.name,
            "location": branch.location,
            "is_active": branch.is_active,
        },
    )
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/users", response_model=List[UserResponse])
def list_users_for_branch_assignment(
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.full_name.asc()).all()
    results = []
    for u in users:
        item = UserResponse.model_validate(u)
        item.branch_id = u.branch_id
        item.branch_name = u.branch.name if u.branch else None
        item.branch_code = u.branch.code if u.branch else None
        results.append(item)
    return results


@router.put("/users/{user_id}", response_model=UserResponse)
def assign_user_branch(
    user_id: int,
    body: UserBranchAssignment,
    current_user: User = Depends(require_role([UserRole.ADMIN])),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if body.branch_id is not None:
        branch = db.query(Branch).filter(Branch.id == body.branch_id).first()
        if not branch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found.")
        if not branch.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot assign an inactive branch.")
    # ADMIN may have no branch (company-wide). PM/others should have a branch.
    if (user.role or "").lower() != UserRole.ADMIN.lower() and body.branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A branch is required for non-admin users.",
        )
    previous_branch_id = user.branch_id
    user.branch_id = body.branch_id
    record_audit(
        db,
        action="USER_BRANCH_ASSIGNED",
        resource=f"user:{user.email}",
        user=current_user,
        branch_id=body.branch_id,
        previous={"branch_id": previous_branch_id},
        new={"branch_id": body.branch_id},
    )
    db.commit()
    db.refresh(user)
    item = UserResponse.model_validate(user)
    item.branch_id = user.branch_id
    item.branch_name = user.branch.name if user.branch else None
    item.branch_code = user.branch.code if user.branch else None
    return item
