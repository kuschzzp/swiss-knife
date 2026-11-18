"""私人素材应用服务：本人所有权、存储配额、图片规范化与文件写入失败补偿。"""

import io
import logging
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.library.models import PersonalAsset
from app.library.poses import parse_pose_document
from app.media.files import MAX_UPLOAD_BYTES, read_reference, write_private_file
from app.persistence.database import utc_now
from app.persistence.models import User

MAX_ASSETS = 100
MAX_STORAGE_BYTES = 100 * 1024 * 1024
LOGGER = logging.getLogger(__name__)


def asset_file(root: Path, user_id: int, asset_id: UUID, revision: str | None = None) -> Path:
    """由站内用户 ID 和 UUID 构造固定路径，不使用用户上传文件名拼接磁盘路径。"""
    suffix = f".{revision}" if revision else ""
    return root / "library" / str(user_id) / f"{asset_id}{suffix}.webp"


def serialize_asset(asset: PersonalAsset) -> dict:
    """输出私人素材的带鉴权站内地址和容量信息，不公开磁盘位置。"""
    return {
        "id": str(asset.id),
        "name": asset.name,
        "kind": asset.kind,
        "url": f"/api/library/assets/{asset.id}/image/"
        + (f"?v={asset.image_revision}" if asset.image_revision else ""),
        "size_bytes": asset.size_bytes,
        "created_at": asset.created_at.isoformat(),
        "pose_document": asset.pose_document,
    }


def asset_usage(db: Session, user_id: int) -> dict:
    """统计本人素材数量与实际存储字节；保存前需在持有所有者锁时重新读取。"""
    count, size = db.execute(
        select(func.count(), func.coalesce(func.sum(PersonalAsset.size_bytes), 0)).where(
            PersonalAsset.user_id == user_id,
        )
    ).one()
    return {"count": count, "bytes": size, "max_count": MAX_ASSETS, "max_bytes": MAX_STORAGE_BYTES}


def list_assets(db: Session, user_id: int) -> dict:
    """仅查询当前所有者的素材，并返回存储用量与配额。"""
    rows = db.scalars(
        select(PersonalAsset)
        .where(PersonalAsset.user_id == user_id)
        .order_by(
            PersonalAsset.created_at.desc(),
            PersonalAsset.id,
        )
    )
    return {"items": [serialize_asset(row) for row in rows], "usage": asset_usage(db, user_id)}


def owned_asset(db: Session, user_id: int, asset_id: UUID) -> PersonalAsset:
    """始终同时匹配 UUID 和所有者；跨用户访问也返回 404，管理员不绕过此规则。"""
    asset = db.scalar(
        select(PersonalAsset).where(PersonalAsset.id == asset_id, PersonalAsset.user_id == user_id)
    )
    if asset is None:
        raise HTTPException(404, "个人素材不存在或已删除。")
    return asset


def lock_owner(db: Session, user_id: int) -> None:
    # 同一所有者的容量检查和新增持有同一行锁，避免并发请求都读到未满额度。
    """锁定所有者记录，将同一用户的容量检查与新增操作串行化；PostgreSQL 负责行级互斥。"""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def cleanup_orphans(db: Session, root: Path, user_id: int) -> None:
    """仅回收本用户目录中超过一小时且无数据库引用的规范文件；跳过符号链接与近期写入。"""
    directory = root / "library" / str(user_id)
    if not directory.is_dir():
        return
    existing = {
        asset_file(root, user_id, asset.id, asset.image_revision).name
        for asset in db.scalars(select(PersonalAsset).where(PersonalAsset.user_id == user_id))
    }
    cutoff = (utc_now() - timedelta(hours=1)).timestamp()
    for file in directory.glob("*.webp"):
        try:
            parts = file.stem.split(".")
            file_id = UUID(parts[0])
            revision = str(UUID(parts[1])) if len(parts) == 2 else None
            if (
                file.name != asset_file(root, user_id, file_id, revision).name
                or file.is_symlink()
                or file.name in existing
                or file.stat().st_mtime >= cutoff
            ):
                continue
            file.unlink()
        except (ValueError, OSError):
            LOGGER.warning("Unable to inspect orphan library asset for user %s", user_id)


def upload_asset(
    db: Session,
    user_id: int,
    root: Path,
    image: UploadFile,
    name: str,
    kind: str,
    pose_document: str | None = None,
) -> dict:
    """在所有者锁内校验数量、解码并去除 EXIF、检查字节额度，再写文件和提交引用；数据库失败补偿删除新文件。"""
    lock_owner(db, user_id)
    cleanup_orphans(db, root, user_id)
    usage = asset_usage(db, user_id)
    if usage["count"] >= MAX_ASSETS:
        raise HTTPException(409, "个人素材最多保存100项，请先删除不再需要的素材。")
    try:
        source = read_reference(image)
        with Image.open(io.BytesIO(source.data)) as original:
            normalized = ImageOps.exif_transpose(original).convert("RGBA")
            output = io.BytesIO()
            normalized.save(output, "WEBP", quality=90, method=4)
        data = output.getvalue()
    except (ValueError, OSError) as exc:
        raise HTTPException(400, "请选择10MB、2000万像素以内的静态PNG、JPEG或WebP图片。") from exc
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "保存后的素材超过10MB，请缩小图片后重试。")
    if usage["bytes"] + len(data) > MAX_STORAGE_BYTES:
        raise HTTPException(409, "个人素材空间已满（100MB），请先删除不再需要的素材。")
    document = parse_pose_document(pose_document, kind)
    asset = PersonalAsset(
        id=uuid4(),
        user_id=user_id,
        name=name,
        kind=kind,
        size_bytes=len(data),
        pose_document=document,
    )
    path = asset_file(root, user_id, asset.id)
    try:
        write_private_file(path, data)
    except OSError:
        raise HTTPException(503, "素材暂时无法保存，请稍后重试。") from None
    db.add(asset)
    try:
        db.commit()
    except DBAPIError:
        # 数据库提交确认丢失时新引用可能已存在；保留文件供确定元数据后回收。
        db.rollback()
        raise
    except Exception:
        db.rollback()
        try:
            path.unlink(missing_ok=True)
        except OSError:
            LOGGER.exception("Unable to compensate a failed library asset upload")
        raise
    return serialize_asset(asset)


def update_asset(
    db: Session,
    user_id: int,
    root: Path,
    asset_id: UUID,
    name: str | None,
    pose_document: str | None,
    image: UploadFile | None,
) -> dict:
    """在本人锁内更新名称和姿势快照；新预览以版本文件与文档一并提交引用。"""
    lock_owner(db, user_id)
    asset = owned_asset(db, user_id, asset_id)
    if name is not None:
        name = name.strip()
        if not name or "\0" in name:
            raise HTTPException(422, "请输入有效的素材名称。")
    document = parse_pose_document(pose_document, asset.kind)
    old_path = asset_file(root, user_id, asset_id, asset.image_revision)
    path = None
    data = None
    if image is not None:
        try:
            source = read_reference(image)
            with Image.open(io.BytesIO(source.data)) as original:
                output = io.BytesIO()
                ImageOps.exif_transpose(original).convert("RGBA").save(
                    output, "WEBP", quality=90, method=4
                )
            data = output.getvalue()
        except (ValueError, OSError):
            raise HTTPException(
                400, "请选择10MB、2000万像素以内的静态PNG、JPEG或WebP图片。"
            ) from None
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(400, "保存后的素材超过10MB，请缩小图片后重试。")
        if asset_usage(db, user_id)["bytes"] - asset.size_bytes + len(data) > MAX_STORAGE_BYTES:
            raise HTTPException(409, "个人素材空间已满（100MB），请先删除不再需要的素材。")
    try:
        if data is not None:
            revision = str(uuid4())
            path = asset_file(root, user_id, asset_id, revision)
            write_private_file(path, data)
            asset.size_bytes = len(data)
            asset.image_revision = revision
        if name is not None:
            asset.name = name
        if pose_document is not None:
            asset.pose_document = document
        db.commit()
    except DBAPIError:
        # COMMIT结果未知时保留新旧文件；元数据决定读取版本，无主版本由后续清理回收。
        db.rollback()
        raise
    except Exception:
        db.rollback()
        if path is not None:
            path.unlink(missing_ok=True)
        raise
    if path is not None:
        try:
            old_path.unlink(missing_ok=True)
        except OSError:
            LOGGER.warning("Unable to remove previous library preview %s", asset_id)
    return serialize_asset(asset)


def delete_asset(db: Session, user_id: int, root: Path, asset_id: UUID) -> None:
    """先删除所有者校验通过的数据库记录，再回收文件；残留孤儿文件可由后续上传清理。"""
    lock_owner(db, user_id)
    asset = owned_asset(db, user_id, asset_id)
    db.delete(asset)
    db.commit()
    try:
        asset_file(root, user_id, asset_id, asset.image_revision).unlink(missing_ok=True)
    except OSError:
        # 引用已删除，旧文件不能再经 API 访问；下次本人上传时回收该孤儿文件。
        LOGGER.exception("Unable to remove deleted library asset %s", asset_id)
