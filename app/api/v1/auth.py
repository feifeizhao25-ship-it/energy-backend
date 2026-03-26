"""Auth API — real implementation with SQLAlchemy."""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_token
from app.config import settings
from app.core.dependencies import get_current_user_id
from app.models.database import User
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse, MagicLinkRequest, MagicLinkVerifyRequest

router = APIRouter(prefix="/auth")


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(body: RegisterRequest, db: AsyncSession = Depends(get_db)):
    """Register new user account."""
    # Check if email already exists
    result = await db.execute(select(User).where(User.email == body.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    user = User(
        id=user_id,
        name=body.name,
        email=body.email,
        password_hash=hash_password(body.password),
        company=getattr(body, 'company', None),
        role=getattr(body, 'role', None),
        country=getattr(body, 'country', None),
        plan="free",
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    access_token = create_access_token(subject=user_id)
    refresh_token = create_refresh_token(subject=user_id)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Authenticate user with email and password."""
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/magic-link", status_code=202)
async def magic_link(body: MagicLinkRequest, db: AsyncSession = Depends(get_db)):
    """Send passwordless magic link to email."""
    import hashlib
    import redis

    # Check if user exists
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()

    # Generate a secure random token
    token_str = f"{body.email}:{uuid.uuid4().hex}:{datetime.now(timezone.utc).timestamp()}"
    token = hashlib.sha256(token_str.encode()).hexdigest()[:32]

    # Store token->email mapping in Redis with 15 min TTL
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        r.setex(f"magiclink:{token}", 900, body.email)  # 15 min TTL
    except Exception:
        # Fallback: skip Redis, still generate token for demo
        pass

    magic_url = f"https://app.energyintelligence.ai/auth/magic-verify?token={token}"

    # Send email via SendGrid (placeholder)
    try:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail
        sg = SendGridAPIClient(settings.SENDGRID_API_KEY)
        msg = Mail(
            from_email=settings.FROM_EMAIL,
            to_emails=body.email,
            subject="Your Magic Link — Energy Intelligence",
            html_content=f"""
            <p>Click the link below to sign in to Energy Intelligence:</p>
            <p><a href="{magic_url}">Sign in to Energy Intelligence</a></p>
            <p>This link expires in 15 minutes. If you did not request this, ignore this email.</p>
            """,
        )
        sg.send(msg)
    except Exception:
        # Dev fallback: print link to logs
        print(f"[Magic Link] Would send to {body.email}: {magic_url}")

    return {"message": f"Magic link sent to {body.email}"}


@router.post("/magic-verify", response_model=TokenResponse)
async def verify_magic_link(body: MagicLinkVerifyRequest, db: AsyncSession = Depends(get_db)):
    """Verify magic link token and return JWT tokens."""
    import hashlib
    import redis

    email = None
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        email = r.get(f"magiclink:{body.token}")
        if email:
            r.delete(f"magiclink:{body.token}")  # One-time use
    except Exception:
        pass

    if not email:
        raise HTTPException(status_code=400, detail="Invalid or expired magic link token")

    # Find or create user
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="No account found for this email. Please register first.")

    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/google")
async def google_oauth(code: str, db: AsyncSession = Depends(get_db)):
    """OAuth2 login with Google — exchange code for tokens and get user info."""
    import httpx

    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=501, detail="Google OAuth not configured")

    # Exchange authorization code for tokens
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": "https://app.energyintelligence.ai/auth/google",
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to exchange Google code for tokens")
        tokens = token_resp.json()
        access_token_google = tokens.get("access_token")

        # Get user info
        user_resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token_google}"},
        )
        if user_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to get Google user info")
        google_user = user_resp.json()

    email = google_user.get("email", "")
    name = google_user.get("name", "Google User")
    google_id = google_user.get("id", "")

    # Find existing user by email, or create new
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user:
        now = datetime.now(timezone.utc)
        user = User(
            id=str(uuid.uuid4()),
            name=name,
            email=email,
            password_hash=hash_password(str(uuid.uuid4())),  # No password for OAuth users
            company=None,
            role=None,
            country=None,
            plan="free",
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        await db.flush()
        await db.refresh(user)

    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(refresh_token: str, db: AsyncSession = Depends(get_db)):
    """Refresh access token using refresh token."""
    try:
        from jose import jwt
        from app.config import settings
        payload = jwt.decode(refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        # Verify user still exists
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    new_access = create_access_token(subject=user_id)
    return TokenResponse(access_token=new_access, refresh_token=refresh_token)
