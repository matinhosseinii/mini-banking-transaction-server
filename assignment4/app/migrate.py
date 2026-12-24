from __future__ import annotations

from app.config import Settings
from app.database import migrate

if __name__ == "__main__":
    settings = Settings.from_env()
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is required")
    migrate(settings.database_url)
