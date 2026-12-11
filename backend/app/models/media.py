import uuid

from sqlalchemy import ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class MediaAsset(UUIDPk, Timestamps, Base):
    """Bytes live in object storage; served only through short-lived signed URLs."""

    __tablename__ = "media_assets"

    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE", use_alter=True), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # photo|logo|gallery|resume|print|invoice|import
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    mime: Mapped[str] = mapped_column(String(80))
    bytes: Mapped[int] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    access_level: Mapped[str] = mapped_column(String(16), default="private")  # private|internal
    scan_status: Mapped[str] = mapped_column(String(16), default="pending")  # clean|infected|skipped|pending
    original_name: Mapped[str | None] = mapped_column(String(255))
