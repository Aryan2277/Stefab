param(
  [Parameter(Mandatory=$true)][string]$CsvPath,
  [string]$Branch
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root 'venv\Scripts\python.exe'
if (!(Test-Path $py)) { $py = 'python' }
$code = @"
import csv, sys
sys.path.insert(0, r'$root')
from app.database import SessionLocal
from app.models.user import User, UserRole
from app.models.branch import Branch
from app.utils.auth import hash_password
from app.utils.password_policy import WeakPasswordError, validate_password_strength
path=r'$CsvPath'; default_branch=r'$Branch'.strip().upper()
db=SessionLocal(); created=0; skipped=0
try:
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        for row in reader:
            email=(row.get('email') or '').strip().lower()
            if not email: continue
            if db.query(User).filter(User.email==email).first(): skipped+=1; continue
            role=(row.get('role') or 'production_manager').strip().lower()
            full=(row.get('full_name') or row.get('name') or email).strip()
            pwd=(row.get('password') or '').strip()
            if not pwd:
                print(f'SKIP {email}: password column is required'); skipped+=1; continue
            try:
                validate_password_strength(pwd)
            except WeakPasswordError as exc:
                print(f'SKIP {email}: {exc}'); skipped+=1; continue
            bcode=(row.get('branch_code') or default_branch).strip().upper()
            branch_id=None
            if bcode:
                b=db.query(Branch).filter(Branch.code==bcode).first()
                if b and b.is_active: branch_id=b.id
            if role != UserRole.ADMIN and not branch_id:
                print(f'SKIP {email}: branch required'); skipped+=1; continue
            db.add(User(email=email, full_name=full, hashed_password=hash_password(pwd), role=role, is_active=True, branch_id=branch_id))
            created+=1
    db.commit(); print(f'Imported users: created={created}, skipped={skipped}')
finally:
    db.close()
"@
& $py -c $code
