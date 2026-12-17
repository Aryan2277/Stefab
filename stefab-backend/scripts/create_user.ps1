param(
  [Parameter(Mandatory=$true)][string]$Email,
  [Parameter(Mandatory=$true)][string]$FullName,
  [Parameter(Mandatory=$true)][string]$Password,
  [Parameter(Mandatory=$true)][ValidateSet('admin','production_manager','procurement','sales')][string]$Role,
  [string]$Branch
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$code = @"
import os, sys
sys.path.insert(0, r'$root')
from app.database import SessionLocal
from app.models.user import User, UserRole
from app.models.branch import Branch
from app.utils.auth import hash_password
from app.utils.password_policy import WeakPasswordError, validate_password_strength
email=r'$Email'.lower().strip(); full=r'$FullName'.strip(); role=r'$Role'; branch_code=r'$Branch'.strip().upper()
try:
    validate_password_strength(r'$Password')
except WeakPasswordError as exc:
    print(f'ERROR: {exc}'); raise SystemExit(2)
db=SessionLocal()
try:
    if db.query(User).filter(User.email==email).first():
        print('ERROR: user already exists'); raise SystemExit(1)
    branch_id=None
    if branch_code:
        b=db.query(Branch).filter(Branch.code==branch_code).first()
        if not b or not b.is_active: print('ERROR: branch not found or inactive'); raise SystemExit(1)
        branch_id=b.id
    if role != UserRole.ADMIN and not branch_id:
        print('ERROR: -Branch is required for non-admin users'); raise SystemExit(1)
    u=User(email=email, full_name=full, hashed_password=hash_password(r'$Password'), role=role, is_active=True, branch_id=branch_id)
    db.add(u); db.commit(); print(f'Created user {email} ({role}) branch_id={branch_id}')
finally:
    db.close()
"@
& $py -c $code
