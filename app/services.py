from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status

from app.schemas import RecordCreate, RecordUpdate, UserCreate, UserUpdate
from app.security import hash_password, verify_password


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _to_bool(value: Any) -> bool:
    return bool(int(value)) if isinstance(value, (int, str)) else bool(value)


def row_to_user(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "role": row["role"],
        "is_active": _to_bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_record(row) -> dict:
    return {
        "id": row["id"],
        "amount": float(row["amount"]),
        "kind": row["kind"],
        "category": row["category"],
        "record_date": row["record_date"],
        "note": row["note"],
        "created_by": row["created_by"],
        "is_deleted": _to_bool(row["is_deleted"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "deleted_at": row["deleted_at"],
    }


def get_user_by_email(connection, email: str) -> dict | None:
    row = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return row_to_user(row) if row else None


def get_user_by_id(connection, user_id: int) -> dict | None:
    row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return row_to_user(row) if row else None


def ensure_default_admin(connection, settings) -> None:
    existing = connection.execute("SELECT id FROM users WHERE email = ?", (settings.admin_email,)).fetchone()
    if existing:
        return
    timestamp = utc_now_iso()
    connection.execute(
        """
        INSERT INTO users (email, password_hash, role, is_active, created_at, updated_at)
        VALUES (?, ?, 'admin', 1, ?, ?)
        """,
        (settings.admin_email, hash_password(settings.admin_password), timestamp, timestamp),
    )
    connection.commit()


def authenticate_user(connection, email: str, password: str) -> dict | None:
    row = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is None:
        return None
    user = row_to_user(row)
    if not user["is_active"]:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return user


def create_user(connection, payload: UserCreate) -> dict:
    existing = get_user_by_email(connection, payload.email)
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
    timestamp = utc_now_iso()
    cursor = connection.execute(
        """
        INSERT INTO users (email, password_hash, role, is_active, created_at, updated_at)
        VALUES (?, ?, ?, 1, ?, ?)
        """,
        (payload.email, hash_password(payload.password), payload.role, timestamp, timestamp),
    )
    connection.commit()
    return get_user_by_id(connection, cursor.lastrowid)


def list_users(connection) -> list[dict]:
    rows = connection.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [row_to_user(row) for row in rows]


def update_user(connection, user_id: int, payload: UserUpdate) -> dict:
    current = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    updates = []
    parameters: list[Any] = []

    if payload.email is not None:
        conflict = connection.execute(
            "SELECT id FROM users WHERE email = ? AND id <> ?",
            (payload.email, user_id),
        ).fetchone()
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already exists")
        updates.append("email = ?")
        parameters.append(payload.email)

    if payload.password is not None:
        updates.append("password_hash = ?")
        parameters.append(hash_password(payload.password))

    if payload.role is not None:
        updates.append("role = ?")
        parameters.append(payload.role)

    if payload.is_active is not None:
        updates.append("is_active = ?")
        parameters.append(1 if payload.is_active else 0)

    if not updates:
        return row_to_user(current)

    updates.append("updated_at = ?")
    parameters.append(utc_now_iso())
    parameters.append(user_id)

    connection.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", parameters)
    connection.commit()
    refreshed = get_user_by_id(connection, user_id)
    if refreshed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return refreshed


def deactivate_user(connection, user_id: int) -> dict:
    return update_user(connection, user_id, UserUpdate(is_active=False))


def _build_record_filters(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    clauses = ["is_deleted = 0"]
    parameters: list[Any] = []

    start_date = filters.get("start_date")
    if start_date:
        clauses.append("record_date >= ?")
        parameters.append(start_date.isoformat() if isinstance(start_date, date) else start_date)

    end_date = filters.get("end_date")
    if end_date:
        clauses.append("record_date <= ?")
        parameters.append(end_date.isoformat() if isinstance(end_date, date) else end_date)

    category = filters.get("category")
    if category:
        clauses.append("LOWER(category) = LOWER(?)")
        parameters.append(category.strip())

    kind = filters.get("kind")
    if kind:
        clauses.append("kind = ?")
        parameters.append(kind)

    search = filters.get("search")
    if search:
        clauses.append("(LOWER(category) LIKE ? OR LOWER(COALESCE(note, '')) LIKE ?)")
        term = f"%{search.strip().lower()}%"
        parameters.extend([term, term])

    return " AND ".join(clauses), parameters


def create_record(connection, actor_id: int, payload: RecordCreate) -> dict:
    timestamp = utc_now_iso()
    cursor = connection.execute(
        """
        INSERT INTO financial_records
            (amount, kind, category, record_date, note, created_by, is_deleted, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            str(Decimal(str(payload.amount))),
            payload.kind,
            payload.category,
            payload.record_date.isoformat(),
            payload.note,
            actor_id,
            timestamp,
            timestamp,
        ),
    )
    connection.commit()
    return get_record(connection, cursor.lastrowid)


def get_record(connection, record_id: int) -> dict | None:
    row = connection.execute("SELECT * FROM financial_records WHERE id = ?", (record_id,)).fetchone()
    return row_to_record(row) if row else None


def list_records(connection, filters: dict[str, Any], page: int, page_size: int) -> dict:
    where_sql, parameters = _build_record_filters(filters)
    count_row = connection.execute(
        f"SELECT COUNT(*) AS total FROM financial_records WHERE {where_sql}",
        parameters,
    ).fetchone()
    offset = (page - 1) * page_size
    rows = connection.execute(
        f"""
        SELECT *
        FROM financial_records
        WHERE {where_sql}
        ORDER BY record_date DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        [*parameters, page_size, offset],
    ).fetchall()
    return {
        "items": [row_to_record(row) for row in rows],
        "total": int(count_row["total"] if count_row else 0),
        "page": page,
        "page_size": page_size,
    }


def update_record(connection, record_id: int, payload: RecordUpdate) -> dict:
    current = connection.execute("SELECT * FROM financial_records WHERE id = ?", (record_id,)).fetchone()
    if current is None or _to_bool(current["is_deleted"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")

    updates = []
    parameters: list[Any] = []

    if payload.amount is not None:
        updates.append("amount = ?")
        parameters.append(str(Decimal(str(payload.amount))))
    if payload.kind is not None:
        updates.append("kind = ?")
        parameters.append(payload.kind)
    if payload.category is not None:
        updates.append("category = ?")
        parameters.append(payload.category)
    if payload.record_date is not None:
        updates.append("record_date = ?")
        parameters.append(payload.record_date.isoformat())
    if payload.note is not None:
        updates.append("note = ?")
        parameters.append(payload.note)

    if not updates:
        return row_to_record(current)

    updates.append("updated_at = ?")
    parameters.append(utc_now_iso())
    parameters.append(record_id)

    connection.execute(f"UPDATE financial_records SET {', '.join(updates)} WHERE id = ?", parameters)
    connection.commit()
    refreshed = get_record(connection, record_id)
    if refreshed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    return refreshed


def delete_record(connection, record_id: int) -> None:
    current = connection.execute("SELECT id FROM financial_records WHERE id = ? AND is_deleted = 0", (record_id,)).fetchone()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
    timestamp = utc_now_iso()
    connection.execute(
        "UPDATE financial_records SET is_deleted = 1, deleted_at = ?, updated_at = ? WHERE id = ?",
        (timestamp, timestamp, record_id),
    )
    connection.commit()


def summary(connection, filters: dict[str, Any]) -> dict:
    where_sql, parameters = _build_record_filters(filters)
    aggregate_row = connection.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN kind = 'income' THEN amount ELSE 0 END), 0) AS income_total,
            COALESCE(SUM(CASE WHEN kind = 'expense' THEN amount ELSE 0 END), 0) AS expense_total,
            COUNT(*) AS record_count
        FROM financial_records
        WHERE {where_sql}
        """,
        parameters,
    ).fetchone()

    category_rows = connection.execute(
        f"""
        SELECT category, COALESCE(SUM(amount), 0) AS total
        FROM financial_records
        WHERE {where_sql}
        GROUP BY category
        ORDER BY total DESC, category ASC
        """,
        parameters,
    ).fetchall()

    kind_rows = connection.execute(
        f"""
        SELECT kind, COALESCE(SUM(amount), 0) AS total
        FROM financial_records
        WHERE {where_sql}
        GROUP BY kind
        ORDER BY kind ASC
        """,
        parameters,
    ).fetchall()

    income_total = float(aggregate_row["income_total"] if aggregate_row else 0)
    expense_total = float(aggregate_row["expense_total"] if aggregate_row else 0)

    return {
        "period_start": filters.get("start_date"),
        "period_end": filters.get("end_date"),
        "record_count": int(aggregate_row["record_count"] if aggregate_row else 0),
        "income_total": income_total,
        "expense_total": expense_total,
        "net_total": income_total - expense_total,
        "categories": [
            {"category": row["category"], "total": float(row["total"])} for row in category_rows
        ],
        "kinds": [
            {"kind": row["kind"], "total": float(row["total"])} for row in kind_rows
        ],
    }
