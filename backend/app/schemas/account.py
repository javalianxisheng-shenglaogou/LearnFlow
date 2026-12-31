"""账号与数据相关的请求与响应模型。"""
from pydantic import BaseModel, Field


class AccountDeleteRequest(BaseModel):
    password: str = Field(min_length=1, max_length=64, description="当前密码，用于二次确认")
