from typing import Annotated
from fastapi import Depends, Path
from sqlalchemy.orm import Session
from ...auth import require_csrf
from ...db import get_db
from ..schemas import MAX_LIMIT

Db = Annotated[Session, Depends(get_db)]
RecordId = Annotated[int, Path(ge=1, le=MAX_LIMIT)]
mutation = [Depends(require_csrf)]
