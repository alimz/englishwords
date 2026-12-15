from datetime import UTC, datetime, timedelta
from math import ceil

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import Passwords, Tokens, digest, matches_token
from app.models import AuthSession, RateLimit, User
from app.schemas import Credentials, Registration, UserView

AUTH_REQUIRED = "Sign in to continue."


class AuthService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], settings: Settings) -> None:
        self.sessions = sessions
        self.settings = settings
        self.passwords = Passwords()

    async def limit(self, address: str, email: str) -> None:
        now = datetime.now(UTC)
        details = "Too many authentication attempts. Try again later."
        expiry = now + timedelta(seconds=self.settings.auth_window_seconds)
        keys = (digest(f"ip:{address}"), digest(f"account:{email}"))
        blocked_until: datetime | None = None
        # A separate transaction keeps failed attempts counted after a login rolls back.
        async with self.sessions.begin() as db:
            for key, limit in zip(
                keys, (self.settings.auth_limit * 3, self.settings.auth_limit), strict=True
            ):
                statement = insert(RateLimit).values(key=key, count=1, expires_at=expiry)
                active = RateLimit.expires_at > now
                result = await db.execute(
                    statement.on_conflict_do_update(
                        index_elements=[RateLimit.key],
                        set_={
                            "count": case((active, RateLimit.count + 1), else_=1),
                            "expires_at": case((active, RateLimit.expires_at), else_=expiry),
                        },
                        where=or_(~active, RateLimit.count < limit),
                    ).returning(RateLimit.count)
                )
                if result.scalar_one_or_none() is None:
                    blocked_until = await db.scalar(
                        select(RateLimit.expires_at).where(RateLimit.key == key)
                    )
                    break
        if blocked_until is not None:
            retry = max(1, ceil((blocked_until - now).total_seconds()))
            raise AppError(429, "auth_rate_limit", details, {"Retry-After": str(retry)})

    async def register(
        self, db: AsyncSession, payload: Registration, previous_token: str | None
    ) -> tuple[UserView, Tokens]:
        hashed = await self.passwords.hash(payload.password)
        statement = (
            insert(User)
            .values(email=payload.email, fullname=payload.fullname, password=hashed)
            .on_conflict_do_nothing(index_elements=[func.lower(func.btrim(User.email))])
            .returning(User)
        )
        user = (await db.scalars(statement)).one_or_none()
        if user is None:
            raise AppError(
                409, "registration_conflict", "An account could not be created with those details."
            )
        return UserView.model_validate(user), await self._rotate(db, user.id, previous_token)

    async def login(
        self, db: AsyncSession, payload: Credentials, previous_token: str | None
    ) -> tuple[UserView, Tokens]:
        account = (
            await db.execute(
                select(User.id, User.password, User.email, User.fullname).where(
                    func.lower(func.btrim(User.email)) == payload.email
                )
            )
        ).one_or_none()
        # Release the read connection before entering the bounded password work queue.
        await db.rollback()
        valid, upgrade = await self.passwords.check(
            payload.password, account.password if account else None
        )
        if not valid or account is None:
            raise AppError(401, "invalid_credentials", "The email or password is incorrect.")
        if upgrade:
            replacement = await self.passwords.hash(payload.password)
            await db.execute(
                update(User)
                .where(User.id == account.id, User.password == account.password)
                .values(password=replacement)
            )
        user = UserView(id=account.id, email=account.email, fullname=account.fullname)
        return user, await self._rotate(db, account.id, previous_token)

    async def _rotate(self, db: AsyncSession, user_id: int, previous_token: str | None) -> Tokens:
        if previous_token and len(previous_token) == 43:
            await db.execute(
                delete(AuthSession).where(AuthSession.token_hash == digest(previous_token))
            )
        tokens = Tokens.create()
        db.add(
            AuthSession(
                token_hash=digest(tokens.session),
                csrf_hash=digest(tokens.csrf),
                user_id=user_id,
                expires_at=datetime.now(UTC) + timedelta(hours=self.settings.session_hours),
            )
        )
        await db.commit()
        return tokens

    async def authenticate(
        self, db: AsyncSession, token: str | None, csrf: str | None, mutation: bool
    ) -> AuthSession:
        if not token or len(token) != 43:
            raise AppError(401, "authentication_required", AUTH_REQUIRED)
        record = await db.get(AuthSession, digest(token))
        if record is None or record.expires_at <= datetime.now(UTC):
            raise AppError(401, "authentication_required", AUTH_REQUIRED)
        if mutation and not matches_token(csrf, record.csrf_hash):
            raise AppError(
                403, "invalid_csrf", "The request could not be verified. Reload and try again."
            )
        return record

    async def logout(self, db: AsyncSession, session: AuthSession) -> None:
        await db.execute(delete(AuthSession).where(AuthSession.token_hash == session.token_hash))
        await db.commit()


async def prune_auth_records(sessions: async_sessionmaker[AsyncSession]) -> None:
    now = datetime.now(UTC)
    async with sessions.begin() as db:
        for model, key, expiry in (
            (AuthSession, AuthSession.token_hash, AuthSession.expires_at),
            (RateLimit, RateLimit.key, RateLimit.expires_at),
        ):
            expired = select(key).where(expiry <= now).order_by(expiry)
            await db.execute(
                delete(model).where(key.in_(expired.limit(1000).with_for_update(skip_locked=True)))
            )


async def profile(db: AsyncSession, user_id: int) -> UserView:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(401, "authentication_required", AUTH_REQUIRED)
    return UserView.model_validate(user)


async def change_name(db: AsyncSession, user_id: int, fullname: str) -> UserView:
    user = await db.scalar(
        update(User).where(User.id == user_id).values(fullname=fullname).returning(User)
    )
    if user is None:
        raise AppError(401, "authentication_required", AUTH_REQUIRED)
    view = UserView.model_validate(user)
    await db.commit()
    return view
