import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONType, SubmissionStatus, Timestamps, UTCDateTime, UUIDPk


class CustomerSubmission(UUIDPk, Timestamps, Base):
    """Details a visitor sent through the public website form. Private to the administrator: nothing here is ever
    served publicly. Approving creates ONE client record (`profile_id`, unique) from `details`.

    `details` is the working copy in the shape of the administrator's client form (routes.identities.IdentityIn), so a
    submission opens in that form and converts without a second data model; `original` keeps what the customer sent.
    The columns name/company/mobile/email repeat `details` only to search and list quickly."""

    __tablename__ = "customer_submissions"

    reference: Mapped[str] = mapped_column(String(16), unique=True)  # shown to the customer, e.g. SFX-7K2M9QPA
    status: Mapped[str] = mapped_column(String(16), default=SubmissionStatus.NEW, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str | None] = mapped_column(String(200))
    mobile: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    card_design: Mapped[str | None] = mapped_column(String(40))  # NULL = the default Black & Gold card
    details: Mapped[dict] = mapped_column(JSONType)
    original: Mapped[dict] = mapped_column(JSONType)
    notes: Mapped[str | None] = mapped_column(Text)  # customer's requirements (administrator only, never published)
    consent_at: Mapped[datetime] = mapped_column(UTCDateTime())
    consent_version: Mapped[str] = mapped_column(String(20))  # privacy notice the customer agreed to
    # Duplicate and flood control. No raw IP: source_hash is a salted hash that changes every day.
    form_key: Mapped[str] = mapped_column(String(64), unique=True)  # one form can create one submission
    dedupe_key: Mapped[str] = mapped_column(String(64), unique=True)  # same content on the same day = one submission
    source_hash: Mapped[str] = mapped_column(String(64), index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), unique=True)
