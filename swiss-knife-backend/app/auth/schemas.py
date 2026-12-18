"""认证接口输入结构：统一限制账号、密码和一次性验证码字段。"""

from uuid import UUID

from pydantic import BaseModel, Field


class Credentials(BaseModel):
    """登录输入边界，限制字段长度以控制密码哈希和数据库查询成本。"""

    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


class LoginCredentials(Credentials):
    """验证码字段按系统设置在服务端决定是否必需。"""

    captcha_id: UUID | None = None
    captcha_answer: str = Field(default="", max_length=12)


class RegistrationCredentials(LoginCredentials):
    """注册在验证码基础上额外要求逐字符确认密码。"""

    password_confirmation: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    """密码变更不接受账号字段，始终针对当前已认证身份。"""

    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)
    password_confirmation: str = Field(min_length=1, max_length=256)
