"""Staff access. Provision once with python -m th_evi.analyst_auth USERNAME."""
import hashlib
import hmac
import secrets
import time
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import (Boolean, Column, Integer, MetaData, String, Table, create_engine,
                        delete, insert, select, update)
from sqlalchemy.exc import IntegrityError

from .db import get_database_url

class StaffRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError:
                # Never echo rejected credentials in validation responses.
                raise HTTPException(422, "ตรวจสอบชื่อผู้ใช้และรหัสผ่าน 12–128 ตัวอักษร") from None
        return handle


router = APIRouter(prefix="/api/analyst", route_class=StaffRoute)
schema = MetaData()
users = Table("analyst_staff", schema,
    Column("username", String(48), primary_key=True),
    Column("password_hash", String(128), nullable=False),
    Column("role", String(16), nullable=False),
    Column("active", Boolean, nullable=False),
    Column("session_hash", String(64), unique=True),
    Column("expires", Integer, nullable=False, default=0))
limits = Table("analyst_login_limits", schema,
    Column("key", String(64), primary_key=True),
    Column("until", Integer, nullable=False),
    Column("attempts", Integer, nullable=False))
COOKIE = "evi_staff"
TTL = 8 * 3600


@lru_cache
def engine():
    return create_engine(get_database_url(), pool_pre_ping=True)


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,48}$")
    password: SecretStr = Field(min_length=12, max_length=128)


class Access(BaseModel):
    role: Literal["viewer", "analyst", "admin"]
    active: bool


class Login(Credentials):
    password: SecretStr = Field(min_length=8, max_length=128)
    replacement: SecretStr | None = Field(None, min_length=12, max_length=128)


class NewUser(Credentials):
    role: Literal["viewer", "analyst", "admin"]


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.get_secret_value().encode(), bytes.fromhex(salt), 600000)
    return salt + ":" + key.hex()


def current(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with engine().connect() as db:
        return db.execute(select(users.c.username, users.c.role, users.c.session_hash).where(
            users.c.session_hash == digest(token), users.c.active.is_(True),
            users.c.expires > int(time.time()))).first()


def staff(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    user = current(request)
    if not user:
        raise HTTPException(401, "กรุณาเข้าสู่ระบบ")
    return user


def same_site(request: Request):
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise HTTPException(403)
    expected = ("application/octet-stream"
                if request.url.path.startswith("/api/analyst/compact/") else "application/json")
    if request.headers.get("content-type", "").split(";")[0] != expected:
        raise HTTPException(415)


def reports(user=Depends(staff)):
    if user.role not in ("analyst", "admin"):
        raise HTTPException(403, "ไม่มีสิทธิ์ดาวน์โหลดรายงาน")
    return user


def admin(user=Depends(staff)):
    if user.role != "admin":
        raise HTTPException(403)
    return user


def throttle(db, key, ceiling, now):
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert
    upsert = pg_insert if db.dialect.name == "postgresql" else sqlite_insert
    count = db.scalar(upsert(limits).values(key=key, until=now+900, attempts=1)
        .on_conflict_do_update(index_elements=[limits.c.key],
                               set_={"attempts": limits.c.attempts+1}).returning(limits.c.attempts))
    return count <= ceiling


@router.post("/login", dependencies=[Depends(same_site)])
def login(body: Login, request: Request, response: Response):
    name = body.username.lower()
    now = int(time.time())
    address = request.client.host if request.client else "unknown"
    secure = request.url.scheme == "https"
    if not secure and request.url.hostname not in ("localhost", "127.0.0.1", "::1", "testserver"):
        raise HTTPException(403, "ต้องเชื่อมต่อผ่าน HTTPS")
    with engine().begin() as db:
        db.execute(delete(limits).where(limits.c.until <= now))
        allowed = throttle(db, digest("ip:"+address), 30, now) and throttle(db, digest(name), 6, now)
        row = db.execute(select(users).where(users.c.username == name)).first()
    if not allowed:
        raise HTTPException(429, "ลองใหม่ในอีก 15 นาที")
    stored = row.password_hash if row else "0"*32 + ":" + "0"*64
    # Temporary hashes carry an absolute activation deadline after the digest.
    salt, value, *deadline = stored.split(":")
    valid = hmac.compare_digest(hash_password(body.password, salt), salt+":"+value)
    if not valid or not row or not row.active:
        if len(body.password.get_secret_value()) < 12:
            raise HTTPException(422, "ตรวจสอบชื่อผู้ใช้หรือรหัสผ่าน")
        raise HTTPException(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
    replacement = stored
    if deadline:
        if now >= int(deadline[0]):
            raise HTTPException(401, "รหัสชั่วคราวหมดอายุ กรุณาติดต่อผู้ดูแล")
        if body.replacement is None:
            response.headers["Cache-Control"] = "no-store"
            return {"change_required": True}
        if body.replacement == body.password:
            raise HTTPException(422, "กรุณาใช้รหัสใหม่")
        replacement = hash_password(body.replacement)
    elif body.replacement is not None:
        raise HTTPException(409, "กรุณาเข้าสู่ระบบใหม่")
    token = secrets.token_urlsafe(32)
    with engine().begin() as db:
        result = db.execute(update(users).where(users.c.username == name, users.c.active.is_(True),
            users.c.password_hash == stored).values(password_hash=replacement, session_hash=digest(token), expires=now+TTL))
        if not result.rowcount:
            raise HTTPException(401)
        db.execute(delete(limits).where(limits.c.key.in_([digest(name),digest("ip:"+address)])))
    response.set_cookie(COOKIE, token, max_age=TTL, secure=secure, httponly=True, samesite="strict")
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}


@router.post("/logout", dependencies=[Depends(same_site)])
def logout(request: Request, response: Response):
    with engine().begin() as db:
        db.execute(update(users).where(users.c.session_hash == digest(request.cookies.get(COOKIE,"")))
                   .values(session_hash=None, expires=0))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user=Depends(staff)):
    return {"username": user.username, "role": user.role}


@router.get("/staff")
def members(user=Depends(admin)):
    with engine().connect() as db:
        return db.execute(select(users.c.username, users.c.role, users.c.active)
                          .order_by(users.c.username)).mappings().all()


@router.post("/staff", dependencies=[Depends(same_site)])
def add(body: NewUser, user=Depends(admin)):
    try:
        with engine().begin() as db:
            db.execute(insert(users).values(username=body.username.lower(), role=body.role,
                password_hash=hash_password(body.password), active=True))
    except IntegrityError:
        raise HTTPException(409, "มีชื่อผู้ใช้นี้แล้ว")
    return {"ok": True}


@router.put("/staff/{name}", dependencies=[Depends(same_site)])
def change(name: str, body: Access, user=Depends(admin)):
    if name == user.username:
        raise HTTPException(403, "ไม่สามารถเปลี่ยนสิทธิ์ตนเอง")
    with engine().begin() as db:
        # Lock the admin set in a stable order before revoking any access.
        admins = db.execute(select(users.c.username).where(users.c.active.is_(True),
            users.c.role == "admin").order_by(users.c.username).with_for_update()).scalars().all()
        if user.username not in admins:
            raise HTTPException(403)
        result = db.execute(update(users).where(users.c.username == name)
            .values(role=body.role, active=body.active, session_hash=None, expires=0))
        if not result.rowcount:
            raise HTTPException(404)
    return {"ok": True}


def initialize_schema():
    # Import table declarations before creating metadata, including on a fresh CLI run.
    from . import analyst_data, analyst_projects, places_budget  # noqa: F401
    schema.create_all(engine())


def main():
    import argparse
    import getpass
    parser = argparse.ArgumentParser()
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("username", nargs="?")
    target.add_argument("--init-schema", action="store_true", help="Create missing tables only")
    args = parser.parse_args()
    if args.init_schema:
        initialize_schema()
        return
    password = getpass.getpass("Admin password (12-128 characters): ")
    if password != getpass.getpass("Confirm: "):
        raise SystemExit("Passwords do not match")
    account = Credentials(username=args.username, password=password)
    initialize_schema()
    with engine().begin() as db:
        if db.scalar(select(users.c.username).limit(1)):
            raise SystemExit("Already provisioned")
        db.execute(insert(users).values(username=account.username.lower(), role="admin",
            password_hash=hash_password(account.password), active=True))


if __name__ == "__main__":
    # Use the same module instance as the routes that register tables on auth.schema.
    from .analyst_auth import main as run
    run()
