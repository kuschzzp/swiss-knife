"""渠道密钥的可逆加密边界与匿名安全标识。

数据库只保存 Fernet 密文；主密钥来自环境配置且不随数据库备份暴露。
解密失败只报告配置错误，不把原始密钥或密文拼入错误信息。"""

import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken


def channel_cipher(key: str) -> Fernet:
    """解析合法的 Fernet 主密钥，配置错误在加解密前立即报告。"""
    try:
        return Fernet(key)
    except (TypeError, ValueError) as exc:
        raise ValueError("STUDIO_CHANNEL_KEY must be a valid Fernet key.") from exc


def encrypt_key(plaintext: str, channel_key: str) -> str:
    """用环境主密钥加密渠道 API Key；加密结果可入库，明文仅在调用期间使用。"""
    return channel_cipher(channel_key).encrypt(plaintext.encode()).decode()


def decrypt_key(ciphertext: str, channel_key: str) -> str:
    """解密渠道 Key；密钥轮换不匹配或密文损坏时返回不泄露内容的统一错误。"""
    try:
        return channel_cipher(channel_key).decrypt(ciphertext.encode()).decode()
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise ValueError("Cannot decrypt the channel API key with STUDIO_CHANNEL_KEY.") from exc


def safety_identifier(secret_key: str, user_id: int) -> str:
    """由主密钥和用户主键派生稳定匿名标识，不上传用户名或可逆账号信息。"""
    digest = hmac.new(
        secret_key.encode(), f"image-safety:{user_id}".encode(), hashlib.sha256
    ).hexdigest()
    return f"user_{digest[:48]}"
