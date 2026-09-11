"""Keep tests isolated from the developer's mutable local RailFlow database."""

import os

# Must be set before application modules are imported during test collection.
os.environ.setdefault("DATABASE_URL", "sqlite:///./railflow_test.db")


def pytest_sessionstart(session):
	"""Create the isolated test schema before authentication tests run."""
	from app.db.database import init_db

	init_db()
