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

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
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
    """Create all tables and departmental views in the database if they do not exist."""
    from sqlalchemy import text
    import app.db.models  # Ensure models are registered
    Base.metadata.create_all(bind=engine)

    # Convenient departmental SQL views for TMS (Engineering), SMMS (S&T), and TDMS (Traction)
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
