from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(db: Session, actor, action: str, entity_type: str, entity_id=None, **meta) -> None:
    """`actor` may be a User or None (system). Never put secrets or full personal data in meta."""
    db.add(AuditLog(actor_id=getattr(actor, "id", None), action=action, entity_type=entity_type,
                    entity_id=str(entity_id) if entity_id else None, meta=meta))
