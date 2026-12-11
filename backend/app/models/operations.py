import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, PrintJobStatus, Timestamps, UUIDPk
from app.models.commerce import OrderItem


class PrintJob(UUIDPk, Timestamps, Base):
    __tablename__ = "print_jobs"

    order_item_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("order_items.id", ondelete="CASCADE"),
                                                     index=True)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"),
                                                          index=True)
    print_asset_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("media_assets.id", ondelete="SET NULL"))
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=PrintJobStatus.QUEUED, index=True)
    qc_status: Mapped[str | None] = mapped_column(String(16))  # passed|failed
    rejected_quantity: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    reprint_of_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("print_jobs.id", ondelete="SET NULL"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    order_item: Mapped[OrderItem] = relationship(lazy="joined")


class Shipment(UUIDPk, Timestamps, Base):
    __tablename__ = "shipments"

    order_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    courier: Mapped[str] = mapped_column(String(120))
    tracking_number: Mapped[str] = mapped_column(String(120))
    tracking_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), default="dispatched")  # dispatched|delivered|returned
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimated_delivery: Mapped[date | None] = mapped_column(Date)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
