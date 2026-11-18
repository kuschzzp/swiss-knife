"""用户名规范化和 Argon2 密码规则；供注册、登录和初始化管理员共用。"""

import re
import secrets
import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

PASSWORD_HASHER = PasswordHasher()
DUMMY_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(32))
USERNAME = re.compile(r"^[\w.@+\-]{1,150}$")


def normalize_username(username: str) -> str:
    """统一全角等兼容字符并校验用户名；大小写折叠由调用方生成唯一查询键。"""
    result = unicodedata.normalize("NFKC", username).strip()
    if not USERNAME.fullmatch(result):
        raise ValueError("请输入 1 至 150 个有效字符作为用户名。")
    return result


def hash_password(password: str) -> str:
    """校验注册密码约束并生成 Argon2 哈希；不保存或返回明文密码。"""
    if len(password) < 8 or len(password) > 256 or password.isdecimal():
        raise ValueError("密码应为 8 至 256 个字符，且不能全为数字。")
    return PASSWORD_HASHER.hash(password)


def password_matches(stored_hash: str, password: str) -> bool:
    """使用 Argon2 校验，遇到非法旧哈希也统一视为凭据不匹配。"""
    try:
        return PASSWORD_HASHER.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False
