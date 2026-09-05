"""
RBAC Models — User roles, system access mapping, and demo users.

Each Indian Railways department system (TMS, SMMS, TDMS, COA, BDMS) is treated
as a separate access scope. Users are assigned a role that maps to one or more
systems.

Demo users are stored in-memory with SHA-256 hashed passwords.
All demo data is clearly labelled synthetic.
"""

import hashlib
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Password hashing (SHA-256 — sufficient for prototype demo)
# ---------------------------------------------------------------------------
SALT = "railflow-sih-26027"


def hash_password(plain: str) -> str:
    """Hash a password with SHA-256 + salt."""
    return hashlib.sha256(f"{SALT}{plain}".encode()).hexdigest()


def verify_password(plain: str, hashed: str) -> bool:
    """Check a plaintext password against a SHA-256 hash."""
    return hash_password(plain) == hashed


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
    UserRole.ENGINEERING: ["dashboard", "tms", "approvals"],
    UserRole.S_AND_T: ["dashboard", "smms"],
    UserRole.TRACTION: ["dashboard", "tdms"],
    UserRole.COA_TRAFFIC: ["dashboard", "coa"],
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
    """Look up a demo user by username."""
    for u in DEMO_USERS:
        if u.username == username:
            return u
    return None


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
