"""Keep tests isolated from the developer's mutable local RailFlow database."""

import os

# Must be set before application modules are imported during test collection.
os.environ.setdefault("DATABASE_URL", "sqlite:///./railflow_test.db")
