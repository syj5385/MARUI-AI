"""Password verification and browser sessions for the key console."""
import asyncio
import hashlib
import hmac
import secrets
import time
from collections import deque

from .backend import BackendError
from .store import digest

COOKIE = "__Host-llm-admin"
SESSION_SECONDS = 8 * 60 * 60
PASSWORD_MIN = 10
PASSWORD_MAX = 256
LOGIN_LIMIT = 8
LOGIN_WINDOW = 60


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024 * 1024)


async def set_password(db, password):
    salt = secrets.token_bytes(16)
    password_hash = await asyncio.to_thread(derive, password, salt)
    async with db.tx():
        await db.run("""
            INSERT INTO web_admin (id, salt, password_hash) VALUES (1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET salt=excluded.salt, password_hash=excluded.password_hash
        """, (salt, password_hash))


class WebLogin:
    def __init__(self, db):
        self.db = db
        self.sessions = {}
        self.attempts = deque()
        self.password_check = asyncio.Lock()

    async def verify_password(self, password):
        """Check an individual decision without creating a browser session."""
        async with self.db.lock:
            record = await self.db.one("SELECT salt, password_hash FROM web_admin WHERE id=1")
        if record is None:
            raise BackendError("web_password_not_configured", 503)

        now = time.monotonic()
        while self.attempts and self.attempts[0] <= now - LOGIN_WINDOW:
            self.attempts.popleft()
        if len(self.attempts) >= LOGIN_LIMIT:
            raise BackendError("web_login_rate_limit", 429)
        self.attempts.append(now)
        async with self.password_check:
            calculated = await asyncio.to_thread(derive, password, record["salt"])
        if not hmac.compare_digest(calculated, record["password_hash"]):
            raise BackendError("web_password_incorrect", 401)

        async with self.db.lock:
            current = await self.db.one("SELECT salt FROM web_admin WHERE id=1")
        if current is None or current["salt"] != record["salt"]:
            raise BackendError("web_password_incorrect", 401)
        if now in self.attempts:
            self.attempts.remove(now)
        return record["salt"]

    async def login(self, password, previous=None):
        salt = await self.verify_password(password)
        now = time.monotonic()
        self.sessions = {key: item for key, item in self.sessions.items() if item[0] > now and item[1] == salt}
        self.logout(previous)
        token = secrets.token_urlsafe(32)
        self.sessions[digest(token)] = (now + SESSION_SECONDS, salt)
        return token

    async def authorize(self, token):
        candidate = digest(token) if token and len(token) == 43 else None
        session = self.sessions.get(candidate)
        if session and session[0] > time.monotonic():
            async with self.db.lock:
                current = await self.db.one("SELECT salt FROM web_admin WHERE id=1")
            if current and current["salt"] == session[1] and candidate in self.sessions:
                return
        self.sessions.pop(candidate, None)
        raise BackendError("web_login_required", 401)

    def logout(self, token):
        if token and len(token) == 43:
            self.sessions.pop(digest(token), None)
