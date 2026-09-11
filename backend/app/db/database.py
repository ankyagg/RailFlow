"""
RailFlow Database Connection & Session Management.

Supports PostgreSQL via DATABASE_URL (e.g. postgresql://user:pass@host:5432/railflow_db)
with SQLite fallback for lightweight development/testing (sqlite:///./railflow.db).
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "sqlite:///./railflow.db"
)

# Fix postgresql:// vs postgres:// if Heroku / Render style URL is provided
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    connect_args["timeout"] = 30  # wait up to 30s for lock to release

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    # SQLite: use a small pool so we never have >2 concurrent writers
    pool_size=1 if DATABASE_URL.startswith("sqlite") else 5,
    max_overflow=2 if DATABASE_URL.startswith("sqlite") else 10,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency for database sessions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables, enable WAL mode (SQLite), and create departmental views."""
    from sqlalchemy import text, event
    import app.db.models  # Ensure models are registered
    Base.metadata.create_all(bind=engine)

    # SQLite schema auto-migration for newly added model columns
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            for table_name, table in Base.metadata.tables.items():
                try:
                    existing_cols = {
                        row[1] for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
                    }
                    if not existing_cols:
                        continue
                    for col in table.columns:
                        if col.name not in existing_cols:
                            col_type = col.type.compile(engine.dialect)
                            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type}"))
                except Exception:
                    pass

    # Enable WAL mode for SQLite — allows concurrent reads while writing
    # This eliminates "database is locked" errors under normal load
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            conn.execute(text("PRAGMA journal_mode=WAL"))
            conn.execute(text("PRAGMA synchronous=NORMAL"))
            conn.execute(text("PRAGMA busy_timeout=30000"))

    # Seed demo users into the users table
    from app.auth.models import seed_users
    with SessionLocal() as db:
        seed_users(db)

    # Departmental SQL views
    with engine.begin() as conn:
        try:
            conn.execute(text("CREATE VIEW IF NOT EXISTS tms_tasks AS SELECT * FROM maintenance_tasks WHERE source_system = 'TMS'"))
            conn.execute(text("CREATE VIEW IF NOT EXISTS smms_tasks AS SELECT * FROM maintenance_tasks WHERE source_system = 'SMMS'"))
            conn.execute(text("CREATE VIEW IF NOT EXISTS tdms_tasks AS SELECT * FROM maintenance_tasks WHERE source_system = 'TDMS'"))
            conn.execute(text("CREATE VIEW IF NOT EXISTS tms_assets AS SELECT * FROM assets WHERE department = 'ENGINEERING'"))
            conn.execute(text("CREATE VIEW IF NOT EXISTS smms_assets AS SELECT * FROM assets WHERE department = 'S_AND_T'"))
            conn.execute(text("CREATE VIEW IF NOT EXISTS tdms_assets AS SELECT * FROM assets WHERE department = 'TRACTION'"))
        except Exception:
            pass  # Views already exist or DB dialect doesn't support IF NOT EXISTS
