import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONType, ReviewStatus, Timestamps, UTCDateTime, UUIDPk, Visibility, utcnow

# Privacy field groups the owner can control (FR-05).
PRIVACY_FIELDS = (
    "email", "phone", "whatsapp", "location", "photo", "social_links", "attachments", "about",
    "education", "experience", "skills", "projects", "certifications", "achievements", "languages",
    "services", "hours", "gallery",
)


class Profile(UUIDPk, Timestamps, Base):
    __tablename__ = "profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Set => company-issued profile (managed by the company, disabled when the employee departs).
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="RESTRICT"), index=True)
    type: Mapped[str] = mapped_column(String(16))
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    title: Mapped[str | None] = mapped_column(String(200))  # designation / professional title
    photo_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(32))
    location: Mapped[str | None] = mapped_column(String(200))
    about: Mapped[str | None] = mapped_column(Text)
    additional_info: Mapped[str | None] = mapped_column(Text)  # free text entered by staff, shown when present
    # Digital page theme ("classic" or "signature" black & gold, matching the Signature PVC card) and cover image.
    theme: Mapped[str] = mapped_column(String(20), default="classic", server_default="classic")
    cover_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    visibility: Mapped[str] = mapped_column(String(16), default=Visibility.PUBLIC)
    status: Mapped[str] = mapped_column(String(20), default=ReviewStatus.DRAFT, index=True)
    published_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("profile_versions.id", ondelete="SET NULL", use_alter=True))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    visiting: Mapped["VisitingCardDetails | None"] = relationship(cascade="all, delete-orphan", uselist=False,
                                                                 lazy="selectin")
    resume: Mapped["ResumeDetails | None"] = relationship(cascade="all, delete-orphan", uselist=False, lazy="selectin")
    published_version: Mapped["ProfileVersion | None"] = relationship(foreign_keys=[published_version_id],
                                                                     post_update=True)
    privacy_rules: Mapped[list["ProfilePrivacy"]] = relationship(cascade="all, delete-orphan", lazy="selectin")

    def rules(self) -> dict[str, str]:
        return {r.field: r.rule for r in self.privacy_rules}


class VisitingCardDetails(UUIDPk, Base):
    __tablename__ = "visiting_card_details"
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), unique=True)
    business_name: Mapped[str | None] = mapped_column(String(200))
    business_logo_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    business_description: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(String(120))
    whatsapp: Mapped[str | None] = mapped_column(String(32))
    website: Mapped[str | None] = mapped_column(String(300))
    address: Mapped[str | None] = mapped_column(Text)
    maps_url: Mapped[str | None] = mapped_column(String(500))
    hours: Mapped[list] = mapped_column(JSONType, default=list)  # [{"day": "Mon-Fri", "time": "9:00-18:00"}]
    # Client's own visiting card as uploaded (original PNG bytes, front and back) and what OCR read from it. The text
    # is kept for reference; the reviewed details live in the profile fields above.
    card_front_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    card_back_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ocr_engine: Mapped[str | None] = mapped_column(String(80))
    ocr_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    card_qr_text: Mapped[str | None] = mapped_column(Text)  # QR content found ON the uploaded card (review only)
    # Optional company brochure (PDF/PNG/JPEG, stored byte-for-byte): digital profile only, never on the physical card.
    brochure_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    # Design of the physical card (services/client_designs.py). NULL = the approved Black & Gold card.
    card_design: Mapped[str | None] = mapped_column(String(40))


class ResumeDetails(UUIDPk, Base):
    __tablename__ = "resume_details"
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), unique=True)
    objective: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    current_company: Mapped[str | None] = mapped_column(String(200))
    resume_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    availability: Mapped[str | None] = mapped_column(String(32))  # open_to_work|employed|not_looking
    portfolio_url: Mapped[str | None] = mapped_column(String(300))
    whatsapp: Mapped[str | None] = mapped_column(String(32))


class _Section(UUIDPk):
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)


class Education(_Section, Base):
    __tablename__ = "education"
    institution: Mapped[str] = mapped_column(String(200))
    degree: Mapped[str | None] = mapped_column(String(200))
    specialization: Mapped[str | None] = mapped_column(String(200))
    start_date: Mapped[str | None] = mapped_column(String(10))
    end_date: Mapped[str | None] = mapped_column(String(10))
    grade: Mapped[str | None] = mapped_column(String(40))


class WorkExperience(_Section, Base):
    __tablename__ = "work_experience"
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[str | None] = mapped_column(String(10))
    end_date: Mapped[str | None] = mapped_column(String(10))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    responsibilities: Mapped[str | None] = mapped_column(Text)


class Skill(_Section, Base):
    __tablename__ = "skills"
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str | None] = mapped_column(String(80))
    proficiency: Mapped[str | None] = mapped_column(String(20))  # beginner|intermediate|advanced|expert


class Project(_Section, Base):
    __tablename__ = "projects"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    technologies: Mapped[list] = mapped_column(JSONType, default=list)
    link: Mapped[str | None] = mapped_column(String(300))


class Certification(_Section, Base):
    __tablename__ = "certifications"
    name: Mapped[str] = mapped_column(String(200))
    issuer: Mapped[str | None] = mapped_column(String(200))
    issue_date: Mapped[str | None] = mapped_column(String(10))
    expiry_date: Mapped[str | None] = mapped_column(String(10))
    credential_id: Mapped[str | None] = mapped_column(String(120))
    credential_url: Mapped[str | None] = mapped_column(String(300))


class Achievement(_Section, Base):
    __tablename__ = "achievements"
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    date: Mapped[str | None] = mapped_column(String(10))


class Language(_Section, Base):
    __tablename__ = "languages"
    name: Mapped[str] = mapped_column(String(80))
    proficiency: Mapped[str | None] = mapped_column(String(20))


class SocialLink(_Section, Base):
    __tablename__ = "social_links"
    platform: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(String(300))


class BusinessService(_Section, Base):
    __tablename__ = "business_services"
    kind: Mapped[str] = mapped_column(String(16), default="service")  # service|product
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)


class GalleryItem(_Section, Base):
    __tablename__ = "gallery_items"
    asset_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="CASCADE"))
    caption: Mapped[str | None] = mapped_column(String(200))


class ProfileVersion(UUIDPk, Base):
    """Immutable content snapshot created on submission. Approved versions are what the public sees."""

    __tablename__ = "profile_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version_number"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    content: Mapped[dict] = mapped_column(JSONType)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ProfileReview(UUIDPk, Base):
    __tablename__ = "profile_reviews"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profile_versions.id", ondelete="SET NULL"))
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    decision: Mapped[str] = mapped_column(String(24))  # approved|changes_requested|rejected|suspended
    remarks: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ProfilePrivacy(UUIDPk, Base):
    __tablename__ = "profile_privacy"
    __table_args__ = (UniqueConstraint("profile_id", "field"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(32))
    rule: Mapped[str] = mapped_column(String(16))


class ProfileAccessGrant(UUIDPk, Base):
    __tablename__ = "profile_access_grants"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    viewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)  # share links
    label: Mapped[str | None] = mapped_column(String(120))
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ProfileAccessRequest(UUIDPk, Base):
    __tablename__ = "profile_access_requests"

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    requester_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|approved|denied|cancelled
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ProfileEvent(UUIDPk, Base):
    """Views, contact clicks, VCF/resume downloads. Session ids are salted daily hashes (no raw IP)."""

    __tablename__ = "profile_events"
    __table_args__ = (Index("ix_profile_events_profile_time", "profile_id", "occurred_at"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(24))  # view|contact_click|vcard_download|resume_download|share
    source: Mapped[str | None] = mapped_column(String(16))  # qr|link|share
    detail: Mapped[str | None] = mapped_column(String(40))  # e.g. phone|email|whatsapp
    session_hash: Mapped[str | None] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
