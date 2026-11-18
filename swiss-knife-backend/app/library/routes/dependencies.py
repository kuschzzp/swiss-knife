"""素材 HTTP 层共用依赖：只声明请求类型、身份和 CSRF 校验。"""

from typing import Annotated

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from app.auth.sessions import require_csrf, require_user
from app.persistence.database import get_db
from app.persistence.models import User

Db = Annotated[Session, Depends(get_db)]
Account = Annotated[User, Depends(require_user)]
ItemId = Annotated[
    str, Path(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$")
]
# 认证并不能替代 CSRF；所有写操作均复用此依赖。
mutation = [Depends(require_csrf)]
