from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import jwt

from backend.database.session import get_db
from backend.database.models import User
from backend.schemas.auth import UserRegister, UserLogin, Token, UserOut, TokenRefreshRequest
from backend.services.auth import AuthService
from backend.utils.security import decode_token
from backend.config import settings

router = APIRouter(prefix="/auth", tags=["Authentication"])
security = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    """FastAPI dependency to extract and validate current authenticated user."""
    token = credentials.credentials
    try:
        payload = decode_token(token, settings.JWT_SECRET_KEY)
        user_id = payload.get("sub")
        token_type = payload.get("type")
        
        if not user_id or token_type != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials token type."
            )
            
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found."
            )
        return user
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again."
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature or malformed credentials."
        )

def check_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency to check if current user is an Admin."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operation forbidden. Admin rights required."
        )
    return current_user


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(schema: UserRegister, db: Session = Depends(get_db)):
    """Register a new user account."""
    return AuthService.register_user(db, schema)

@router.post("/login", response_model=Token)
def login(schema: UserLogin, db: Session = Depends(get_db)):
    """Authenticate credentials and generate access/refresh tokens."""
    return AuthService.authenticate_user(db, schema)

@router.post("/refresh")
def refresh(schema: TokenRefreshRequest, db: Session = Depends(get_db)):
    """Exchanges a valid refresh token for a fresh access token."""
    return AuthService.refresh_access_token(db, schema)

@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Retrieve the current user's profile details."""
    return current_user
