import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import JSON, DateTime, MetaData, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

import app.db.mysql  # noqa: F401  (MySQL type and table rules for models and migrations)

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


def aware(dt: datetime | None) -> datetime | None:
    """MySQL and SQLite return naive datetimes; they are stored as UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class UTCDateTime(TypeDecorator):
    """Every stored time is read back as UTC *with* its time zone, on every database. Without it the API would send
    times with no zone and browsers would show them as local time (5:30 hours early in India)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return aware(value)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class RoleName(StrEnum):
    INDIVIDUAL = "individual"
    EMPLOYEE = "employee"
    COMPANY_ADMIN = "company_admin"
    ADMIN = "admin"  # Sofzenix administrator
    OPERATOR = "operator"  # printing operator


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"  # anonymised on the user's request; orders/invoices retained


class CompanyStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class MemberStatus(StrEnum):
    ACTIVE = "active"
    DEPARTED = "departed"


class MemberRole(StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class ProfileType(StrEnum):
    VISITING = "visiting"
    RESUME = "resume"


class Visibility(StrEnum):
    PUBLIC = "public"
    UNLISTED = "unlisted"  # reachable by link/QR, not indexed
    PRIVATE = "private"  # authorised viewers only
    DISABLED = "disabled"  # reveals nothing


class ReviewStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"
    SUSPENDED = "suspended"
    ARCHIVED = "archived"


class SubmissionStatus(StrEnum):
    NEW = "new"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"  # a client record exists (not public yet)
    PUBLISHED = "published"  # that client is published
    REJECTED = "rejected"


class FieldRule(StrEnum):
    PUBLIC = "public"
    PRIVATE = "private"  # owner, managers and access grantees
    HIDDEN = "hidden"  # owner and managers only


class QRStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"
    REVOKED = "revoked"


class OrderStatus(StrEnum):
    CREATED = "created"
    PAYMENT_PENDING = "payment_pending"
    PAYMENT_FAILED = "payment_failed"
    PAID = "paid"
    DESIGN_APPROVED = "design_approved"
    QUEUED = "queued"
    PRINTING = "printing"
    QC = "qc"
    REPRINT = "reprint"
    PACKED = "packed"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


class PaymentStatus(StrEnum):
    CREATED = "created"
    PAID = "paid"
    FAILED = "failed"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class PrintJobStatus(StrEnum):
    QUEUED = "queued"
    PRINTING = "printing"
    QC = "qc"
    PASSED = "passed"
    FAILED = "failed"
