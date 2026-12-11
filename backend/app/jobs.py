"""Scheduled operations jobs (safe in production). Run from cron / a scheduler container:

  python -m app.jobs reconcile [--older-than-minutes 10]
      Recover payments stuck in 'created' (checkout callback and webhook both missed) by asking the gateway, refund
      duplicate captures, and sync pending refunds. Idempotent; run every 10-15 minutes.
"""
import json
import sys

from app.db.session import SessionLocal
from app.services import orders


def main(argv: list[str]) -> int:
    if argv[:1] != ["reconcile"]:
        print(__doc__)
        return 2
    minutes = int(argv[argv.index("--older-than-minutes") + 1]) if "--older-than-minutes" in argv else 10
    with SessionLocal() as db:
        print(json.dumps(orders.reconcile_all(db, minutes)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
