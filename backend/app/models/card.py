import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONType, QRStatus, ReviewStatus, Timestamps, UUIDPk, utcnow


class QRCode(UUIDPk, Timestamps, Base):
    """Encodes only the resolver URL /q/{token}; never personal data. Token is stable across profile edits."""

    __tablename__ = "qr_codes"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    url: Mapped[str] = mapped_column(String(300))
    label: Mapped[str] = mapped_column(String(80), default="Default")
    status: Mapped[str] = mapped_column(String(16), default=QRStatus.ACTIVE)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("qr_codes.id", ondelete="SET NULL"))
    svg_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    png_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))


class QRScanLog(UUIDPk, Base):
    __tablename__ = "qr_scan_logs"
    __table_args__ = (Index("ix_qr_scan_logs_qr_time", "qr_id", "scanned_at"),)

    qr_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("qr_codes.id", ondelete="CASCADE"))
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    device: Mapped[str | None] = mapped_column(String(32))  # mobile|tablet|desktop
    browser: Mapped[str | None] = mapped_column(String(32))
    session_hash: Mapped[str | None] = mapped_column(String(64))
    access_result: Mapped[str] = mapped_column(String(16))  # ok|restricted|disabled|revoked|unavailable


class CardTemplate(UUIDPk, Timestamps, Base):
    __tablename__ = "card_templates"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(16))  # visiting|resume
    orientation: Mapped[str] = mapped_column(String(16))  # landscape|portrait
    premium: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("template_versions.id", ondelete="SET NULL", use_alter=True))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))

    current_version: Mapped["TemplateVersion | None"] = relationship(foreign_keys=[current_version_id],
                                                                    post_update=True, lazy="joined")


class TemplateVersion(UUIDPk, Base):
    """Immutable declarative layout (front/back JSON). Designs pin a version."""

    __tablename__ = "template_versions"
    __table_args__ = (UniqueConstraint("template_id", "version"),)

    template_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("card_templates.id", ondelete="CASCADE"),
                                                   index=True)
    version: Mapped[int] = mapped_column(Integer)
    spec: Mapped[dict] = mapped_column(JSONType)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CardDesign(UUIDPk, Timestamps, Base):
    __tablename__ = "card_designs"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    template_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("template_versions.id", ondelete="RESTRICT"))
    qr_code_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("qr_codes.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(120), default="My card")
    settings: Mapped[dict] = mapped_column(JSONType, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default=ReviewStatus.DRAFT, index=True)
    review_remarks: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    # Frozen at approval: exactly what will be printed (built from the published profile version).
    approved_layout: Mapped[dict | None] = mapped_column(JSONType)
    pdf_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))

    template_version: Mapped[TemplateVersion] = relationship(lazy="joined")
