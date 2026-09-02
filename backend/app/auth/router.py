"""
Auth API Router — login and user profile endpoints.

POST /api/auth/login  — authenticate and receive JWT
GET  /api/auth/me     — get current user profile (requires token)
GET  /api/auth/roles  — list all available demo roles (for quick-login UI)
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.jwt_handler import create_access_token, get_current_user
from app.auth.models import (
    DEMO_USERS,
    ROLE_COLOR,
    ROLE_DISPLAY,
    ROLE_SYSTEM_MAP,
    LoginRequest,
    LoginResponse,
    User,
    build_user_profile,
    get_demo_user,
    verify_password,
)

router = APIRouter()


@router.post("/login", response_model=LoginResponse, summary="Authenticate user")
def login(body: LoginRequest):
    """
    Validate credentials against demo user store and return a JWT.

    Demo accounts:
      eng_officer / railflow123  → Engineering
      snt_inspector / railflow123 → S&T
      trd_engineer / railflow123  → Traction
      coa_controller / railflow123 → COA Traffic
      admin / admin123            → Admin (all systems)
    """
    demo_user = get_demo_user(body.username)
    if demo_user is None or not verify_password(body.password, demo_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token = create_access_token(demo_user.username, demo_user.role.value)
    user_profile = build_user_profile(demo_user)

    return LoginResponse(
        access_token=token,
        user=user_profile,
    )


@router.get("/me", response_model=User, summary="Get current user profile")
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile and allowed systems."""
    return current_user


@router.get("/roles", summary="List available demo roles for quick login")
def list_roles():
    """
    Returns all demo user roles with display names for the quick-login
    role picker on the login page.
    """
    roles = []
    for demo_user in DEMO_USERS:
        roles.append({
            "username": demo_user.username,
            "role": demo_user.role.value,
            "display_name": demo_user.display_name,
            "designation": demo_user.designation,
            "role_label": ROLE_DISPLAY[demo_user.role],
            "color": ROLE_COLOR[demo_user.role],
            "allowed_systems": ROLE_SYSTEM_MAP[demo_user.role],
        })
    return roles
