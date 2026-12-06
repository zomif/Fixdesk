import sys
from pathlib import Path

# Allow running from anywhere: put the project root (the folder with app/) on the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal
from app.models import User, Role

if len(sys.argv) != 2:
    raise SystemExit("Usage: py scripts/promote_superadmin.py account@example.com")

email = sys.argv[1].strip().lower()
db = SessionLocal()
try:
    user = db.query(User).filter_by(email=email).first()
    if user is None:
        raise SystemExit(f"No account found for {email}. Register on the website first.")
    user.role = Role.superadmin
    user.is_banned = False
    db.commit()
    print(f"Superadmin access granted to {user.email}")
finally:
    db.close()
