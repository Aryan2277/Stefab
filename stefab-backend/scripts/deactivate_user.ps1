param([Parameter(Mandatory=$true)][string]$Email)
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
email=r'$Email'.lower().strip()
db=SessionLocal()
try:
    u=db.query(User).filter(User.email==email).first()
    if not u: print('ERROR: user not found'); raise SystemExit(1)
    u.is_active=False
    record_audit(db, action='USER_DEACTIVATED', resource=f'user:{email}', user=u,
                 previous={'is_active': True}, new={'is_active': False},
                 details='Account deactivated via scripts/deactivate_user')
    db.commit(); print(f'Deactivated user {email}')
finally:
    db.close()
"@
& $py -c $code
