"""认证图形验证码：用途隔离、私有答案摘要、短时效与原子单次消费。

验证码图片只包含可见字符，JSON不返回答案；数据库保存带站点密钥的摘要。
消费使用 DELETE RETURNING，同一挑战并发提交也只能有一个请求取得校验权。
"""

import base64
import hashlib
import hmac
import io
import secrets
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, Request, Response
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import String, Uuid, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.persistence.database import Base, UTCDateTime, utc_now

CAPTCHA_COOKIE = "registration_challenge"
ChallengePurpose = Literal["register", "login", "admin/login"]
CHALLENGE_COOKIES = {
    "register": CAPTCHA_COOKIE,
    "login": "login_challenge",
    "admin/login": "admin_login_challenge",
}
CAPTCHA_TTL = timedelta(minutes=3)
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


class CaptchaChallenge(Base):
    """复用短期挑战表，用途写入签名域以隔离注册、普通登录与管理员登录。"""

    __tablename__ = "registration_challenges"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    answer_digest: Mapped[str] = mapped_column(String(64))
    binding_key: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


def generate_answer() -> str:
    """避开0/O、1/I等易混淆字符，使用系统随机数生成五位验证码。"""
    return "".join(secrets.choice(ALPHABET) for _ in range(5))


def signed_digest(secret: str, value: str) -> str:
    """摘要绑定站点密钥；单独泄漏数据库不能离线枚举短验证码。"""
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def request_binding(request: Request, nonce: str, purpose: ChallengePurpose = "register") -> str:
    """把挑战绑定到HttpOnly随机浏览器令牌与来源，不向数据库写入原始IP。"""
    settings = request.app.state.settings
    address = request.client.host if request.client else ""
    if settings.trust_proxy:
        address = request.headers.get("X-Real-IP") or address
    return signed_digest(settings.secret_key, f"captcha-binding:{purpose}:{nonce}:{address}")


def answer_digest(
    request: Request, identifier: UUID, answer: str, purpose: ChallengePurpose = "register"
) -> str:
    """忽略用户输入的字母大小写和首尾空白，其他字符必须完整匹配。"""
    return signed_digest(
        request.app.state.settings.secret_key,
        f"captcha-answer:{purpose}:{identifier}:{answer.strip().upper()}",
    )


def render_captcha(answer: str) -> str:
    """生成高对比PNG，轻量干扰不遮住字符；图片内无可提取答案的文本元数据。"""
    image = Image.new("RGB", (220, 76), "#f2f6fc")
    draw = ImageDraw.Draw(image)
    for _ in range(110):
        x, y = secrets.randbelow(220), secrets.randbelow(76)
        draw.ellipse((x, y, x + 1, y + 1), fill="#c4d3e9")
    for _ in range(4):
        draw.line(
            [(0, secrets.randbelow(76)), (220, secrets.randbelow(76))],
            fill="#cfdbec",
            width=1,
        )
    font = ImageFont.load_default(size=36)
    for index, character in enumerate(answer):
        glyph = Image.new("RGBA", (45, 60))
        ImageDraw.Draw(glyph).text((8, 8), character, font=font, fill="#234f88")
        glyph = glyph.rotate(secrets.randbelow(17) - 8, Image.Resampling.BICUBIC)
        image.paste(glyph, (10 + index * 40, 7 + secrets.randbelow(5)), glyph)
    output = io.BytesIO()
    image.save(output, "PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()


def clean_expired_challenges(db: Session, now: datetime | None = None) -> None:
    """删除已过期挑战；调用方统一管理事务，不对长期账号数据做清理。"""
    db.execute(delete(CaptchaChallenge).where(CaptchaChallenge.expires_at <= (now or utc_now())))


def issue_challenge(
    request: Request, response: Response, db: Session, purpose: ChallengePurpose = "register"
) -> dict:
    """刷新时撤销同浏览器旧挑战，并签发三分钟内有效的新图片。"""
    cookie = CHALLENGE_COOKIES[purpose]
    nonce = request.cookies.get(cookie, "")
    if len(nonce) != 43:
        nonce = secrets.token_urlsafe(32)
    binding = request_binding(request, nonce, purpose)
    identifier, answer = uuid4(), generate_answer()
    expires = utc_now() + CAPTCHA_TTL
    clean_expired_challenges(db)
    db.execute(delete(CaptchaChallenge).where(CaptchaChallenge.binding_key == binding))
    db.add(
        CaptchaChallenge(
            id=identifier,
            answer_digest=answer_digest(request, identifier, answer, purpose),
            binding_key=binding,
            expires_at=expires,
        )
    )
    # 图片先编码，确保编码失败时不会留下已提交但用户无法读取的挑战。
    image = render_captcha(answer)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        cookie,
        nonce,
        max_age=int(CAPTCHA_TTL.total_seconds()),
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="lax",
        path=f"/api/{purpose}",
    )
    return {"id": str(identifier), "image": image, "expires_at": expires.isoformat()}


def consume_challenge(
    request: Request,
    db: Session,
    identifier: UUID,
    answer: str,
    purpose: ChallengePurpose = "register",
) -> None:
    """原子消费后再比较答案；输错、过期或并发重放都需要重新刷新挑战。"""
    nonce = request.cookies.get(CHALLENGE_COOKIES[purpose], "")
    if len(nonce) != 43:
        raise HTTPException(400, "验证码已失效，请刷新后重试。")
    row = db.execute(
        delete(CaptchaChallenge)
        .where(
            CaptchaChallenge.id == identifier,
            CaptchaChallenge.binding_key == request_binding(request, nonce, purpose),
        )
        .returning(CaptchaChallenge.answer_digest, CaptchaChallenge.expires_at)
    ).first()
    # 失败也提交消费，后续凭据错误或认证事务回滚不会使验证码重新有效。
    db.commit()
    if row is None or row.expires_at <= utc_now():
        raise HTTPException(400, "验证码已失效，请刷新后重试。")
    if not hmac.compare_digest(
        row.answer_digest, answer_digest(request, identifier, answer, purpose)
    ):
        raise HTTPException(400, "验证码不正确，请刷新后重试。")
