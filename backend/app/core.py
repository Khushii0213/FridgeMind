import hashlib
import hmac
import os
import secrets
from datetime import timedelta
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import get_db
from .models import Household, HouseholdMember, Refrigerator, SessionToken, ShelfLocation, User, utc_now


DEMO_EMAIL = "demo@fridgemind.local"
VENDOR_DEMO_EMAIL = "vendor@fridgemind.local"
DEMO_PASSWORD = "FridgeMindDemo!"
DEFAULT_PREFERENCES = {
    "diet": "all",
    "units": "metric",
    "currency": "INR",
    "notifications": True,
    "privacy": True,
}
router = APIRouter(prefix="/api", tags=["Authentication & settings"])
bearer = HTTPBearer(auto_error=False)
Db = Annotated[Session, Depends(get_db)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
SESSION_COOKIE = "fridgemind_session"
SessionCookie = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def canonical_email(value: str) -> str:
    value = value.strip().casefold()
    if value in {DEMO_EMAIL, VENDOR_DEMO_EMAIL}:
        return value
    from pydantic import TypeAdapter, ValidationError

    try:
        return str(TypeAdapter(EmailStr).validate_python(value)).casefold()
    except ValidationError as error:
        raise HTTPException(422, "Enter a valid email address.") from error


class LoginBody(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegisterBody(LoginBody):
    name: DisplayName
    password: str = Field(min_length=8, max_length=128)
    household_name: str | None = Field(default=None, max_length=120)
    role: Literal["customer", "vendor"] = "customer"


class PreferencesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Literal["all", "none", "vegetarian", "vegan", "gluten-free", "omnivore", "pescatarian", "eggetarian", "dairy-free", "no preference"] | None = None
    units: Literal["metric", "imperial"] | None = None
    currency: Literal["INR", "USD", "EUR", "GBP"] | None = None
    notifications: bool | None = None
    privacy: bool | None = None
    expiry_notifications: bool | None = None
    restock_notifications: bool | None = None
    private_scans: bool | None = None
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("Use an IANA time zone, such as Asia/Kolkata.") from error
        return value


class ProfileBody(BaseModel):
    name: DisplayName | None = None
    household_name: str | None = Field(default=None, max_length=120)
    preferences: PreferencesBody | None = None


def hash_password(password: str, salt: bytes | None = None):
    salt = salt or os.urandom(16)
    value = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024)
    return f"scrypt${salt.hex()}${value.hex()}"


def verify_password(password: str, reference: str) -> bool:
    try:
        method, salt, _ = reference.split("$")
        return method == "scrypt" and hmac.compare_digest(hash_password(password, bytes.fromhex(salt)), reference)
    except (ValueError, TypeError):
        return False


# Perform comparable work for missing users and invalid passwords.
DUMMY_HASH = hash_password("placeholder credential")


def encode_token(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(db: Session, user: User):
    token = secrets.token_urlsafe(32)
    db.execute(delete(SessionToken).where(SessionToken.user_id == user.id, SessionToken.expires_at <= utc_now()))
    db.add(SessionToken(
        token_hash=encode_token(token),
        user_id=user.id,
        expires_at=utc_now() + timedelta(days=7),
    ))
    return token


def get_user(db: Db, credentials: Credentials, session_cookie: SessionCookie = None) -> User:
    token = credentials.credentials if credentials else session_cookie
    if token:
        user = db.scalar(
            select(User)
            .join(SessionToken, SessionToken.user_id == User.id)
            .where(SessionToken.token_hash == encode_token(token), SessionToken.expires_at > utc_now())
        )
        if user:
            return user
    raise HTTPException(401, "Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


current_user = get_user
CurrentUser = Annotated[User, Depends(get_user)]


def require_vendor(user: CurrentUser) -> User:
    if user.role != "vendor":
        raise HTTPException(403, "Vendor access is required.")
    return user


def require_household(user: CurrentUser) -> int:
    if user.household_id is None:
        raise HTTPException(403, "A customer household is required.")
    return user.household_id


def create_household(db: Session, name: str):
    household = Household(name=name)
    db.add(household)
    db.flush()
    refrigerator = Refrigerator(household_id=household.id)
    db.add(refrigerator)
    db.flush()
    for label in ("Top shelf", "Middle shelf", "Bottom shelf", "Crisper drawer", "Door", "Freezer", "Pantry"):
        db.add(ShelfLocation(refrigerator_id=refrigerator.id, name=label))
    return household


def create_user(db: Session, *, name, email, password, role="customer", household_name=None):
    household = create_household(db, household_name or f"{name.split()[0]}'s kitchen") if role == "customer" else None
    user = User(
        household_id=household.id if household else None,
        name=name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        preferences=DEFAULT_PREFERENCES.copy(),
    )
    db.add(user)
    db.flush()
    if household:
        db.add(HouseholdMember(household_id=household.id, user_id=user.id))
    return user


def user_data(db: Session, user: User):
    household = db.get(Household, user.household_id) if user.household_id else None
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "household_id": user.household_id,
        "household_name": household.name if household else None,
        "preferences": DEFAULT_PREFERENCES | (user.preferences or {}),
        "is_demo": user.email in {DEMO_EMAIL, VENDOR_DEMO_EMAIL},
    }


def set_session_cookie(response: Response, token: str):
    response.set_cookie(SESSION_COOKIE, token, max_age=604800, httponly=True, samesite="strict",
                        secure=os.getenv("SESSION_COOKIE_SECURE", "").lower() in {"1", "true"})


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterBody, db: Db, response: Response):
    email = canonical_email(payload.email)
    if email in {DEMO_EMAIL, VENDOR_DEMO_EMAIL} or db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account already uses this email address.")
    try:
        user = create_user(db, name=payload.name, email=email, password=payload.password, role=payload.role,
                           household_name=(payload.household_name or "").strip() or None)
        token = create_token(db, user)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "An account already uses this email address.") from error
    set_session_cookie(response, token)
    return {"token": token, "token_type": "bearer", "user": user_data(db, user)}


@router.post("/auth/login")
def login(payload: LoginBody, db: Db, response: Response):
    email = canonical_email(payload.email)
    user = db.scalar(select(User).where(User.email == email))
    verified = verify_password(payload.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not verified:
        raise HTTPException(401, "The email or password was incorrect.")
    token = create_token(db, user)
    db.commit()
    set_session_cookie(response, token)
    return {"token": token, "token_type": "bearer", "user": user_data(db, user)}


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(db: Db, user: CurrentUser, credentials: Credentials, session_cookie: SessionCookie = None):
    tokens = {encode_token(token) for token in (credentials.credentials if credentials else None, session_cookie) if token}
    db.execute(delete(SessionToken).where(SessionToken.token_hash.in_(tokens), SessionToken.user_id == user.id))
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")
    return response


@router.get("/users/me")
def profile(db: Db, user: CurrentUser):
    return user_data(db, user)


@router.patch("/users/me")
def update_profile(payload: ProfileBody, db: Db, user: CurrentUser):
    if payload.name is not None:
        user.name = payload.name
    if payload.household_name is not None and user.household_id:
        household = db.get(Household, user.household_id)
        household.name = payload.household_name.strip() or household.name
    if payload.preferences:
        user.preferences = (user.preferences or {}) | payload.preferences.model_dump(exclude_none=True)
    db.commit()
    return user_data(db, user)


@router.get("/users/me/household")
def my_household(db: Db, user: CurrentUser):
    household_id = require_household(user)
    record = db.get(Household, household_id)
    members = db.execute(
        select(HouseholdMember, User).join(User, User.id == HouseholdMember.user_id)
        .where(HouseholdMember.household_id == household_id)
    ).all()
    refrigerators = db.scalars(select(Refrigerator).where(Refrigerator.household_id == household_id)).all()
    return {
        "id": record.id, "name": record.name,
        "members": [{"id": member.id, "name": person.name, "role": member.role} for member, person in members],
        "refrigerators": [{"id": fridge.id, "name": fridge.name} for fridge in refrigerators],
    }


@router.post("/demo/reset")
def reset_demo(db: Db, user: CurrentUser):
    if user.email != DEMO_EMAIL:
        raise HTTPException(403, "Only the demo household can be reset.")
    from .seed import reset_and_seed_demo

    reset_and_seed_demo(db, user)
    return {"ok": True, "user": user_data(db, user)}
