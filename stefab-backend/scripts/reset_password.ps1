param(
  [Parameter(Mandatory=$true)][string]$Email,
  [Parameter(Mandatory=$true)][string]$Password
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$code = @"
import sys
sys.path.insert(0, r'$root')
from app.database import SessionLocal
from app.models.user import User
from app.services.audit_service import record_audit
from app.utils.auth import hash_password
from app.utils.password_policy import WeakPasswordError, validate_password_strength
email=r'$Email'.lower().strip()
try:
    validate_password_strength(r'$Password')
except WeakPasswordError as exc:
    print(f'ERROR: {exc}'); raise SystemExit(2)
db=SessionLocal()
try:
    u=db.query(User).filter(User.email==email).first()
    if not u: print('ERROR: user not found'); raise SystemExit(1)
    u.hashed_password=hash_password(r'$Password')
    record_audit(db, action='PASSWORD_RESET', resource=f'user:{email}', user=u,
                 details='Password reset via scripts/reset_password')
    db.commit(); print(f'Password reset for {email}')
finally:
    db.close()
"@
& $py -c $code
