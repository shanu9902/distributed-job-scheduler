from typing import Optional
from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
from uuid import UUID

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters")
    full_name: str = Field(..., min_length=1, description="Full name cannot be empty")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "email": "developer@company.com",
                    "password": "strongpassword123",
                    "full_name": "John Doe"
                }
            ]
        }
    }

class UserLogin(BaseModel):
    email: EmailStr
    password: str

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "email": "developer@company.com",
                    "password": "strongpassword123"
                }
            ]
        }
    }

class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    role: str
    user: UserOut

class TokenData(BaseModel):
    user_id: Optional[str] = None
    token_type: Optional[str] = None

class TokenRefreshRequest(BaseModel):
    refresh_token: str
