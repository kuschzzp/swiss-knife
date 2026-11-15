from cryptography.fernet import Fernet, InvalidToken


def channel_cipher(key: str) -> Fernet:
    try:
        return Fernet(key)
    except (TypeError, ValueError) as exc:
        raise ValueError("STUDIO_CHANNEL_KEY must be a valid Fernet key.") from exc


def encrypt_key(plaintext: str, channel_key: str) -> str:
    return channel_cipher(channel_key).encrypt(plaintext.encode()).decode()


def decrypt_key(ciphertext: str, channel_key: str) -> str:
    try:
        return channel_cipher(channel_key).decrypt(ciphertext.encode()).decode()
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise ValueError("Cannot decrypt the channel API key with STUDIO_CHANNEL_KEY.") from exc
