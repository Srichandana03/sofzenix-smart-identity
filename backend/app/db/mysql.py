"""MySQL 8.4 rules for the shared schema (imported by app.models, so they apply to the models, metadata.create_all and
every Alembic migration alike). SQLite and PostgreSQL are unaffected.

The models and migrations use generic SQLAlchemy types. On MySQL a few of them would silently change meaning, so
they are compiled differently here (only the generic types; an explicit MySQL type is left alone):

- DateTime -> DATETIME(6): plain DATETIME rounds to whole seconds (sessions, version order and scan history need
  sub-second precision, as on PostgreSQL). Values are stored as UTC; MySQL keeps no time zone and the application
  treats naive values as UTC (models.base.aware).
- LargeBinary -> LONGBLOB: BLOB stops at 64 KB; stored_files keeps uploads of several megabytes.
- Text -> MEDIUMTEXT: TEXT stops at 64 KB (PostgreSQL text is unlimited); MEDIUMTEXT holds 16 MB.
- Every table: ENGINE=InnoDB (transactions, foreign keys), DEFAULT CHARSET=utf8mb4 (all of Unicode, including
  emoji and Indian scripts) and COLLATE=utf8mb4_0900_bin: comparisons are exact and case-sensitive, like PostgreSQL,
  so QR tokens, slugs and signed keys never match a differently-cased value. Searches stay case-insensitive because
  ILIKE is compiled as LOWER(column) LIKE LOWER(pattern).
"""
from sqlalchemy import DateTime, LargeBinary, Text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import CreateTable

MYSQL_CHARSET = "utf8mb4"
MYSQL_COLLATION = "utf8mb4_0900_bin"
TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": MYSQL_CHARSET, "mysql_collate": MYSQL_COLLATION}


@compiles(DateTime, "mysql")
def _datetime(element, compiler, **kw):
    if type(element) is DateTime:
        return "DATETIME(6)"
    return compiler.visit_datetime(element, **kw)


@compiles(LargeBinary, "mysql")
def _blob(element, compiler, **kw):
    if type(element) is LargeBinary:
        return "LONGBLOB"
    return compiler.visit_large_binary(element, **kw)


@compiles(Text, "mysql")
def _text(element, compiler, **kw):
    if type(element) is Text and element.length is None:
        return "MEDIUMTEXT"
    return compiler.visit_text(element, **kw)


@compiles(CreateTable, "mysql")
def _create_table(element, compiler, **kw):
    """Give every new table the engine, character set and collation above unless it names its own."""
    table = element.element
    for key, value in TABLE_OPTIONS.items():
        if not table.dialect_kwargs.get(key):
            table.dialect_kwargs[key] = value
    return compiler.visit_create_table(element, **kw)
