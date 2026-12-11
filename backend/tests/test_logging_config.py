"""LOG_FORMAT=json produces one parseable JSON object per record, including extra fields."""
import json
import logging

from app.core.logging_config import JsonFormatter, configure_logging


def test_json_formatter_emits_parseable_records_with_extras():
    rec = logging.makeLogRecord({"name": "sofzenix", "levelname": "WARNING", "levelno": 30, "msg": "paid %s",
                                 "args": ("ORD-1",), "order_id": "ORD-1"})
    out = json.loads(JsonFormatter().format(rec))
    assert out["msg"] == "paid ORD-1" and out["level"] == "WARNING" and out["order_id"] == "ORD-1" and "ts" in out


def test_configure_logging_switches_formatter():
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        configure_logging("json")
        assert isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)
        configure_logging("text")
        assert not isinstance(logging.getLogger().handlers[0].formatter, JsonFormatter)
    finally:  # restore pytest's handlers (caplog) exactly
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
