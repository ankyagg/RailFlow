"""
RBAC Models — User roles, system access mapping, and demo users.

Each Indian Railways department system (TMS, SMMS, TDMS, COA, BDMS) is treated
as a separate access scope. Users are assigned a role that maps to one or more
systems.

Demo users are stored in-memory with bcrypt-hashed passwords.
All demo data is clearly labelled synthetic.
"""

from enum import Enum
from typing import Dict, List, Optional

import bcrypt
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Password hashing — bcrypt
# ---------------------------------------------------------------------------
def _password_bytes(plain: str) -> bytes:
    """Normalize arbitrary-length input before bcrypt's 72-byte limit."""
    import hashlib
    return hashlib.sha256(plain.encode("utf-8")).digest()


def hash_password(plain: str) -> str:
    """Hash a password with bcrypt and a per-password random salt."""
    return bcrypt.hashpw(_password_bytes(plain), bcrypt.gensalt()).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    """Check legacy direct-bcrypt and current prehashed-bcrypt passwords."""
    try:
        encoded_hash = hashed.encode("ascii")
        try:
            if bcrypt.checkpw(plain.encode("utf-8"), encoded_hash):
                return True
        except ValueError:
            pass
        return bcrypt.checkpw(_password_bytes(plain), encoded_hash)
    except (ValueError, UnicodeEncodeError):
        return False


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
class UserRole(str, Enum):
    ENGINEERING = "ENGINEERING"
    S_AND_T = "S_AND_T"
    TRACTION = "TRACTION"
    COA_TRAFFIC = "COA_TRAFFIC"
    ADMIN = "ADMIN"


# ---------------------------------------------------------------------------
# Role → Allowed system tabs
# ---------------------------------------------------------------------------
ROLE_SYSTEM_MAP: Dict[UserRole, List[str]] = {
    # Department officers need planner read/sign-off access for their own
    # concurrence; final Line Clear remains restricted to COA/Admin APIs.
    UserRole.ENGINEERING: ["dashboard", "tms", "planner"],
    UserRole.S_AND_T: ["dashboard", "smms", "planner"],
    UserRole.TRACTION: ["dashboard", "tdms", "planner"],
    UserRole.COA_TRAFFIC: ["dashboard", "coa", "recovery"],
    UserRole.ADMIN: ["dashboard", "tms", "smms", "tdms", "coa", "planner", "approvals"],
}

# Role → Display labels for the UI
ROLE_DISPLAY: Dict[UserRole, str] = {
    UserRole.ENGINEERING: "P.Way / Engineering Officer",
    UserRole.S_AND_T: "Signal & Telecom Inspector",
    UserRole.TRACTION: "OHE / Traction Distribution Engineer",
    UserRole.COA_TRAFFIC: "Chief Operations Controller",
    UserRole.ADMIN: "Divisional Railway Manager (Admin)",
}

# Role → Department colour used in the UI
ROLE_COLOR: Dict[UserRole, str] = {
    UserRole.ENGINEERING: "cyan",
    UserRole.S_AND_T: "purple",
    UserRole.TRACTION: "amber",
    UserRole.COA_TRAFFIC: "emerald",
    UserRole.ADMIN: "rose",
}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------
class User(BaseModel):
    """A RailFlow platform user with RBAC metadata."""
    username: str
    role: UserRole
    display_name: str
    designation: str = ""
    allowed_systems: List[str] = Field(default_factory=list)
    color: str = "cyan"


class LoginRequest(BaseModel):
    username: str
    password: str


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole
    display_name: str = Field(..., min_length=2, max_length=128)
    designation: str = Field("", max_length=128)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User


# ---------------------------------------------------------------------------
# Demo users (synthetic, in-memory)
# ---------------------------------------------------------------------------
class DemoUser(BaseModel):
    username: str
    hashed_password: str
    role: UserRole
    display_name: str
    designation: str


DEMO_USERS: List[DemoUser] = [
    DemoUser(
        username="eng_officer",
        hashed_password=hash_password("railflow123"),
        role=UserRole.ENGINEERING,
        display_name="Rajesh Kumar",
        designation="Sr. Section Engineer (P.Way)",
    ),
    DemoUser(
        username="snt_inspector",
        hashed_password=hash_password("railflow123"),
        role=UserRole.S_AND_T,
        display_name="Priya Sharma",
        designation="Signal Inspector Grade-I",
    ),
    DemoUser(
        username="trd_engineer",
        hashed_password=hash_password("railflow123"),
        role=UserRole.TRACTION,
        display_name="Amit Patil",
        designation="Assistant Electrical Engineer (OHE)",
    ),
    DemoUser(
        username="coa_controller",
        hashed_password=hash_password("railflow123"),
        role=UserRole.COA_TRAFFIC,
        display_name="Suresh Iyer",
        designation="Chief Operations Manager",
    ),
    DemoUser(
        username="admin",
        hashed_password=hash_password("admin123"),
        role=UserRole.ADMIN,
        display_name="Dr. Meera Joshi",
        designation="Divisional Railway Manager",
    ),
]


def get_demo_user(username: str) -> Optional[DemoUser]:
    """Look up a demo user by username from the in-memory list (used during seeding)."""
    for u in DEMO_USERS:
        if u.username == username:
            return u
    return None


def get_user_from_db(username: str, db) -> Optional[DemoUser]:
    """
    Look up a user by username from the `users` DB table.
    Returns a DemoUser-compatible object so the rest of the auth flow
    (verify_password, build_user_profile) works unchanged.
    Returns None if the user doesn't exist or is inactive.
    """
    from app.db.models import UserModel
    row: Optional[UserModel] = (
        db.query(UserModel)
        .filter(UserModel.username == username, UserModel.is_active == True)
        .first()
    )
    if row is None:
        return None
    return DemoUser(
        username=row.username,
        hashed_password=row.hashed_password,
        role=UserRole(row.role),
        display_name=row.display_name,
        designation=row.designation or "",
    )


def build_user_profile(demo_user: DemoUser) -> User:
    """Convert a DemoUser into the public User model."""
    return User(
        username=demo_user.username,
        role=demo_user.role,
        display_name=demo_user.display_name,
        designation=demo_user.designation,
        allowed_systems=ROLE_SYSTEM_MAP[demo_user.role],
        color=ROLE_COLOR[demo_user.role],
    )


# ---------------------------------------------------------------------------
# DB seeding — upserts all demo users into the `users` table on startup.
# Existing rows are skipped (INSERT OR IGNORE / ON CONFLICT DO NOTHING) so
# manually changed passwords survive a restart.
# ---------------------------------------------------------------------------

def seed_users(db) -> None:
    """
    Upsert demo users into the `users` table.
    Called once from init_db() after tables are created.
    Skips rows that already exist so live password changes are preserved.
    """
    from app.db.models import UserModel

    for demo in DEMO_USERS:
        existing = db.query(UserModel).filter(UserModel.username == demo.username).first()
        if existing is None:
            db.add(UserModel(
                username=demo.username,
                hashed_password=demo.hashed_password,
                role=demo.role.value,
                display_name=demo.display_name,
                designation=demo.designation,
                is_active=True,
                is_synthetic=True,
            ))
    db.commit()
