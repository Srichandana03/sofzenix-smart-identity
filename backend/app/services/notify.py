"""In-app notifications + email (FR-13). Email goes through the configured adapter (console or SMTP)."""
import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import EmailOutbox, Notification, User

log = logging.getLogger("sofzenix.notify")


def send_email(db: Session, to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailOutbox(to_email=to, subject=subject, body=body)
    db.add(msg)
    if s.email_backend == "console":
        log.info("EMAIL (console adapter, not sent) to=%s subject=%s\n%s", to, subject, body)
        return
    try:
        em = EmailMessage()
        em["From"], em["To"], em["Subject"] = s.email_from, to, subject
        em.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(em)
        msg.sent = True
    except (OSError, smtplib.SMTPException) as e:  # keep the outbox row for retry/inspection
        msg.error = str(e)[:500]
        log.warning("SMTP send failed to %s: %s", to, e)


def notify(db: Session, user: User | None, title: str, message: str, type_: str, link: str | None = None,
           email: bool = True) -> None:
    if not user:
        return
    db.add(Notification(user_id=user.id, title=title, message=message, type=type_, link=link))
    if email:
        url = f"\n\n{get_settings().public_web_url.rstrip('/')}{link}" if link else ""
        send_email(db, user.email, title, message + url)


def notify_admins(db: Session, title: str, message: str, link: str | None = None) -> None:
    """In-app notice to every active Sofzenix admin (review queues, replacement requests, new companies)."""
    from sqlalchemy import select

    from app.models import Role, RoleName, UserRole

    admins = db.scalars(select(User).join(UserRole, UserRole.user_id == User.id).join(Role, Role.id == UserRole.role_id)
                        .where(Role.name == RoleName.ADMIN, User.status == "active"))
    for admin in admins:
        notify(db, admin, title, message, "review", link, email=False)
