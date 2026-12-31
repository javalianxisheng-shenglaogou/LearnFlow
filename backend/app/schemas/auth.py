"""认证相关的请求与响应模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=30,
        pattern=r"^[a-zA-Z0-9_]+$",
        description="用户名，3-30 位字母、数字或下划线",
    )
    email: EmailStr
    password: str = Field(min_length=6, max_length=64, description="密码，6-64 位")


class LoginRequest(BaseModel):
    account: str = Field(min_length=1, max_length=255, description="用户名或邮箱")
    password: str = Field(min_length=1, max_length=64)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PasswordChangeRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=64, description="当前密码")
    new_password: str = Field(min_length=6, max_length=64, description="新密码，6-64 位")
