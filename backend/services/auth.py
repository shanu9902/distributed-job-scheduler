from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from datetime import timedelta
import jwt

from backend.database.models import User, UserRole
from backend.schemas.auth import UserRegister, UserLogin, Token, UserOut, TokenRefreshRequest
from backend.utils.security import get_password_hash, verify_password, create_access_token, create_refresh_token, decode_token
from backend.config import settings

class AuthService:
    @staticmethod
    def register_user(db: Session, schema: UserRegister) -> User:
        """Register a new user in the system."""
        # Check if email is already taken
        existing_user = db.query(User).filter(User.email == schema.email).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A user with this email address already exists."
            )
        
        # Create user
        # Note: If database is empty, make first user an admin for easy setup
        is_first_user = db.query(User).count() == 0
        role = UserRole.ADMIN if is_first_user else UserRole.MEMBER
        
        new_user = User(
            email=schema.email,
            password_hash=get_password_hash(schema.password),
            full_name=schema.full_name,
            role=role
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return new_user

    @staticmethod
    def authenticate_user(db: Session, schema: UserLogin) -> Token:
        """Authenticate user and return access & refresh tokens."""
        user = db.query(User).filter(User.email == schema.email).first()
        if not user or not verify_password(schema.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password.",
                headers={"WWW-Authenticate": "Bearer"},
            )
            
        access_token = create_access_token(subject=user.id)
        refresh_token = create_refresh_token(subject=user.id)
        
        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            role=user.role,
            user=UserOut.model_validate(user)
        )

    @staticmethod
    def refresh_access_token(db: Session, schema: TokenRefreshRequest) -> dict:
        """Verify refresh token and generate new access token."""
        try:
            payload = decode_token(schema.refresh_token, settings.JWT_REFRESH_SECRET_KEY)
            user_id = payload.get("sub")
            token_type = payload.get("type")
            
            if not user_id or token_type != "refresh":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid refresh token."
                )
                
            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found."
                )
                
            # Create new access token
            access_token = create_access_token(subject=user.id)
            return {
                "access_token": access_token,
                "token_type": "bearer"
            }
            
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired. Please log in again."
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token."
            )
