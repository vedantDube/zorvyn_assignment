from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    db_path: Path
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 12 * 60
    admin_email: str = "admin@example.com"
    admin_password: str = "Admin123!"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        db_path=Path(os.getenv("FINANCE_DB_PATH", "data/finance.db")),
        jwt_secret=os.getenv("FINANCE_JWT_SECRET", "dev-secret-key-change-me-32-bytes-minimum"),
        jwt_algorithm=os.getenv("FINANCE_JWT_ALGORITHM", "HS256"),
        access_token_minutes=int(os.getenv("FINANCE_ACCESS_TOKEN_MINUTES", "720")),
        admin_email=os.getenv("FINANCE_ADMIN_EMAIL", "admin@example.com"),
        admin_password=os.getenv("FINANCE_ADMIN_PASSWORD", "Admin123!"),
    )
