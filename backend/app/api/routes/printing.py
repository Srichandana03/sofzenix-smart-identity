"""Printing operator console (FR-11): assigned jobs, production files, QC, reprints, packing, dispatch.

Operators see only jobs assigned to them (admins see all) and can make only production status changes.
"""
import io
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import Principal, require_operator
from app.db.session import get_db
from app.models import MediaAsset, Order, OrderItem, OrderStatus, PrintJob, PrintJobStatus, Shipment, User
from app.schemas import Url
from app.services import orders as osvc
from app.services import storage
from app.services.audit import audit

router = APIRouter(prefix="/printing", tags=["printing"])


class JobStatusIn(BaseModel):
    status: Literal["printing", "qc"]
    notes: str | None = Field(None, max_length=1000)


class QCIn(BaseModel):
    passed: bool
    rejected_quantity: int = Field(0, ge=0)
    notes: str | None = Field(None, max_length=1000)


class ShipmentIn(BaseModel):
    courier: str = Field(min_length=2, max_length=120)
    tracking_number: str = Field(min_length=3, max_length=120)
    tracking_url: Url = None  # http(s) only: rendered as a link
    estimated_delivery: date | None = None


def _visible(p: Principal, job: PrintJob, act: bool = False) -> bool:
    """Operators see their own jobs plus unassigned queued jobs (to claim them); they act only on their own."""
    if p.is_admin or job.operator_id == p.id:
        return True
    return not act and job.operator_id is None and job.status == PrintJobStatus.QUEUED


def job_out(db: Session, j: PrintJob, files: bool = False) -> dict:
    item = j.order_item
    order = db.get(Order, item.order_id)
    out = {"id": str(j.id), "order_id": str(order.id), "order_number": order.order_number,
           "order_status": order.status, "order_item_id": str(item.id), "status": j.status, "qc_status": j.qc_status,
           "quantity": j.quantity, "rejected_quantity": j.rejected_quantity, "finish": item.finish,
           "template": item.design_snapshot.get("template"), "orientation": item.design_snapshot.get("orientation"),
           "notes": j.notes, "reprint_of_id": str(j.reprint_of_id) if j.reprint_of_id else None,
           "operator_id": str(j.operator_id) if j.operator_id else None, "created_at": j.created_at,
           "completed_at": j.completed_at}
    if files:
        links = {}
        for name, aid in (item.print_files or {}).items():
            a = db.get(MediaAsset, uuid.UUID(aid))
            if a:
                links[name] = storage.signed_url(a.id, a.storage_key, a.mime, seconds=900)
        out["files"] = links
        out["spec"] = {"width_mm": item.design_snapshot["width_mm"], "height_mm": item.design_snapshot["height_mm"],
                       "bleed_mm": item.design_snapshot.get("bleed_mm"), "thickness_mm": item.design_snapshot.get(
                           "thickness_mm"), "corner_radius_mm": item.design_snapshot.get("corner_radius_mm"),
                       "color_mode": item.design_snapshot.get("color_mode", "rgb"), "min_dpi": 300}
        out["shipping"] = order.shipping
    return out


def _job(db: Session, job_id, p: Principal, act: bool = False) -> PrintJob:
    j = db.get(PrintJob, job_id)
    if not j or not _visible(p, j, act):
        raise HTTPException(404, "Job not found")
    return j


def _order_for_operator(db: Session, order_id, p: Principal) -> Order:
    o = db.get(Order, order_id)
    if not o:
        raise HTTPException(404, "Order not found")
    if not p.is_admin and not db.scalar(select(PrintJob.id).join(OrderItem).where(
            OrderItem.order_id == o.id, PrintJob.operator_id == p.id)):
        raise HTTPException(404, "Order not found")
    return o


@router.get("/jobs")
def jobs(state: Literal["open", "done", "all"] = "open", p: Principal = Depends(require_operator),
         db: Session = Depends(get_db)):
    stmt = select(PrintJob).order_by(PrintJob.created_at)
    if not p.is_admin:
        unassigned = (PrintJob.operator_id.is_(None)) & (PrintJob.status == PrintJobStatus.QUEUED)
        stmt = stmt.where((PrintJob.operator_id == p.id) | unassigned)
    if state == "open":
        stmt = stmt.where(PrintJob.status.in_((PrintJobStatus.QUEUED, PrintJobStatus.PRINTING, PrintJobStatus.QC)))
    elif state == "done":
        stmt = stmt.where(PrintJob.status.in_((PrintJobStatus.PASSED, PrintJobStatus.FAILED)))
    return [job_out(db, j) for j in db.scalars(stmt.limit(500)).unique()]


@router.get("/jobs/{job_id}")
def job(job_id: uuid.UUID, p: Principal = Depends(require_operator), db: Session = Depends(get_db)):
    return job_out(db, _job(db, job_id, p), files=True)


@router.post("/jobs/{job_id}/claim")
def claim(job_id: uuid.UUID, p: Principal = Depends(require_operator), db: Session = Depends(get_db)):
    j = db.get(PrintJob, job_id)
    if not j:
        raise HTTPException(404, "Job not found")
    if j.operator_id and j.operator_id != p.id and not p.is_admin:
        raise HTTPException(404, "Job not found")
    if j.operator_id and j.operator_id != p.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Job is assigned to another operator")
    j.operator_id = p.id
    db.commit()
    return job_out(db, j)


@router.post("/jobs/{job_id}/status")
def job_status(job_id: uuid.UUID, body: JobStatusIn, p: Principal = Depends(require_operator),
               db: Session = Depends(get_db)):
    j = _job(db, job_id, p, act=True)
    allowed = {PrintJobStatus.QUEUED: {"printing"}, PrintJobStatus.PRINTING: {"qc"}}
    if body.status not in allowed.get(j.status, set()):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot move job from {j.status} to {body.status}")
    j.status = body.status
    if body.notes:
        j.notes = body.notes
    order = db.get(Order, j.order_item.order_id)
    j.order_item.status = body.status
    osvc.sync_order_from_jobs(db, order, p.user, operator=not p.is_admin)
    audit(db, p.user, f"print_job.{body.status}", "print_job", j.id)
    db.commit()
    return job_out(db, j)


@router.post("/jobs/{job_id}/qc")
def qc(job_id: uuid.UUID, body: QCIn, p: Principal = Depends(require_operator), db: Session = Depends(get_db)):
    """Record QC. Failure (or rejected cards) creates a reprint job and moves the order to 'reprint'."""
    j = _job(db, job_id, p, act=True)
    if j.status != PrintJobStatus.QC:
        raise HTTPException(status.HTTP_409_CONFLICT, "Job is not in quality check")
    if body.rejected_quantity > j.quantity:
        raise HTTPException(422, "Rejected quantity exceeds job quantity")
    order = db.get(Order, j.order_item.order_id)
    if order.status != OrderStatus.QC:
        osvc.sync_order_from_jobs(db, order, p.user, operator=not p.is_admin)
    passed = body.passed and body.rejected_quantity == 0
    j.qc_status = "passed" if passed else "failed"
    j.status = PrintJobStatus.PASSED if passed else PrintJobStatus.FAILED
    j.rejected_quantity, j.notes, j.completed_at = body.rejected_quantity, body.notes or j.notes, datetime.now(UTC)
    j.order_item.status = "qc_passed" if passed else "reprint"
    if not passed:
        qty = body.rejected_quantity or j.quantity
        db.add(PrintJob(order_item_id=j.order_item_id, operator_id=j.operator_id, print_asset_id=j.print_asset_id,
                        quantity=qty, reprint_of_id=j.id, notes=f"Reprint: {body.notes or 'QC failed'}"))
        if order.status == OrderStatus.QC:
            osvc.transition(db, order, OrderStatus.REPRINT, p.user, body.notes or "QC failed",
                            operator=not p.is_admin)
    audit(db, p.user, f"print_job.qc_{j.qc_status}", "print_job", j.id, rejected=body.rejected_quantity)
    db.commit()
    return job_out(db, j)


@router.post("/orders/{order_id}/pack")
def pack(order_id: uuid.UUID, p: Principal = Depends(require_operator), db: Session = Depends(get_db)):
    o = _order_for_operator(db, order_id, p)
    jobs_ = osvc.latest_jobs(db, o)
    if not jobs_ or any(j.status != PrintJobStatus.PASSED for j in jobs_) or len(jobs_) != len(o.items):
        raise HTTPException(status.HTTP_409_CONFLICT, "Every item must pass quality check before packing")
    osvc.transition(db, o, OrderStatus.PACKED, p.user, "Packed", operator=not p.is_admin)
    for it in o.items:
        it.status = "packed"
    db.commit()
    return {"status": o.status}


def dispatch_order(db: Session, o: Order, body, actor: User, *, operator: bool) -> Shipment:
    s = Shipment(order_id=o.id, courier=body.courier, tracking_number=body.tracking_number,
                 tracking_url=body.tracking_url, estimated_delivery=body.estimated_delivery,
                 dispatched_at=datetime.now(UTC))
    db.add(s)
    osvc.transition(db, o, OrderStatus.DISPATCHED, actor, f"{body.courier} {body.tracking_number}", operator=operator)
    return s


@router.post("/orders/{order_id}/dispatch")
def dispatch(order_id: uuid.UUID, body: ShipmentIn, p: Principal = Depends(require_operator),
             db: Session = Depends(get_db)):
    o = _order_for_operator(db, order_id, p)
    dispatch_order(db, o, body, p.user, operator=not p.is_admin)
    db.commit()
    return {"status": o.status}


@router.get("/batch.pdf")
def batch_pdf(job_ids: str = Query(..., max_length=2000, description="Comma-separated print job ids"),
              kind: Literal["sheet", "bleed", "card"] = "sheet", p: Principal = Depends(require_operator),
              db: Session = Depends(get_db)):
    """Bulk batch: one PDF with the production files of several jobs (in the given order) for a single print run.
    Operators may batch only jobs assigned to them."""
    import pypdfium2

    ids = [x for x in (s.strip() for s in job_ids.split(",")) if x]
    if not 1 <= len(ids) <= 100:
        raise HTTPException(422, "Give between 1 and 100 job ids")
    try:
        jobs = [_job(db, uuid.UUID(i), p, act=True) for i in ids]
    except ValueError as e:
        raise HTTPException(422, "Invalid job id") from e
    files = []
    for j in jobs:
        aid = (j.order_item.print_files or {}).get(kind)
        if not aid:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Job {j.id} has no {kind} file")
        files.append(storage.read_bytes(db.get(MediaAsset, uuid.UUID(aid)).storage_key))
    from app.services.pdf import _PDFIUM_LOCK
    with _PDFIUM_LOCK:  # PDFium is not thread-safe
        out = pypdfium2.PdfDocument.new()
        try:
            for data in files:
                src = pypdfium2.PdfDocument(data)
                out.import_pages(src)
                src.close()
            buf = io.BytesIO()
            out.save(buf)
        finally:
            out.close()
    audit(db, p.user, "print_job.batch_download", "print_job", None, jobs=ids, kind=kind)
    db.commit()
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="batch-{kind}-{len(jobs)}-jobs.pdf"',
                             "Cache-Control": "no-store"})
