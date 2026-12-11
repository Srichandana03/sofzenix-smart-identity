import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.deps import Principal, get_principal
from app.db.session import get_db
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == p.id)
                      .order_by(Notification.created_at.desc()).limit(100))
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == p.id, Notification.read_at.is_(None)))
    return {"unread": unread, "items": [{"id": str(n.id), "title": n.title, "message": n.message, "type": n.type,
                                         "link": n.link, "read": bool(n.read_at), "created_at": n.created_at}
                                        for n in rows]}


@router.post("/{notification_id}/read", status_code=204)
def mark_read(notification_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != p.id:
        raise HTTPException(404, "Not found")
    n.read_at = n.read_at or datetime.now(UTC)
    db.commit()


@router.post("/read-all", status_code=204)
def mark_all_read(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == p.id, Notification.read_at.is_(None))
               .values(read_at=datetime.now(UTC)))
    db.commit()
