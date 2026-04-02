# Finance Data Processing and Access Control Backend

Production-style backend API for a finance dashboard.

This project is built to demonstrate:

- clean backend structure
- data persistence
- authentication and authorization
- financial data CRUD workflows
- dashboard summary/aggregation APIs
- input validation and robust error handling

It uses FastAPI, SQLite, and JWT bearer authentication.

## What This Project Does

The API manages users and financial records, then computes summary insights for dashboards.

Key capabilities:

- user registration and login
- role-based access control (RBAC)
- admin user management
- record creation, listing, update, and soft-delete
- filtering and search on records
- aggregate summary endpoint (income, expense, net, by category, by type)

## Tech Stack

- Python 3.14+
- FastAPI
- SQLite (file-based database)
- PyJWT (token auth)
- pytest + FastAPI TestClient (tests)

## Project Structure

app/

- main.py: FastAPI app, route definitions, auth dependencies, RBAC checks
- config.py: environment-based settings
- database.py: SQLite schema and connection helpers
- schemas.py: Pydantic request/response models
- security.py: password hashing and JWT encode/decode
- services.py: business logic and SQL operations

tests/

- test_api.py: end-to-end API tests for auth, RBAC, records, and summary

## Roles and Permissions

- viewer
  - can view records and summary
  - cannot create/update/delete records
  - cannot manage users

- analyst
  - can view records and summary
  - cannot create/update/delete records
  - cannot manage users

- admin
  - full access
  - can manage users
  - can create/update/delete financial records

## Default Admin Account

The application seeds a default admin user at startup if it does not exist.

- email: admin@example.com
- password: Admin123!

Change this in production using environment variables.

## Environment Variables

- FINANCE_DB_PATH
  - default: data/finance.db
  - location of SQLite database file

- FINANCE_JWT_SECRET
  - default: dev-secret-key-change-me-32-bytes-minimum
  - secret used to sign JWT tokens

- FINANCE_JWT_ALGORITHM
  - default: HS256

- FINANCE_ACCESS_TOKEN_MINUTES
  - default: 720
  - access token lifetime in minutes

- FINANCE_ADMIN_EMAIL
  - default: admin@example.com

- FINANCE_ADMIN_PASSWORD
  - default: Admin123!

## Setup and Run

From the project root:

1. Create virtual environment (if needed)

python -m venv .venv

2. Install dependencies

.venv\Scripts\python.exe -m pip install -r requirements.txt

3. Start server

.venv\Scripts\python.exe -m uvicorn app.main:app --reload

Server URLs:

- API base: http://127.0.0.1:8000
- Interactive docs (Swagger): http://127.0.0.1:8000/docs

## How To Use (Typical Flow)

1. Get token as admin

- POST /auth/token
- body:

  {
  "email": "admin@example.com",
  "password": "Admin123!"
  }

2. Use token in Authorization header

- Authorization: Bearer <access_token>

3. Create a financial record (admin)

- POST /records
- body example:

  {
  "amount": 5000,
  "kind": "income",
  "category": "Salary",
  "record_date": "2026-04-01",
  "note": "Base salary"
  }

4. List records with filters

- GET /records?start_date=2026-04-01&end_date=2026-04-30&kind=income&page=1&page_size=20

5. View dashboard summary

- GET /summary

6. Manage users (admin only)

- GET /users
- POST /users
- PATCH /users/{user_id}
- DELETE /users/{user_id} (deactivates user)

## Endpoint Reference

Health:

- GET /health

Auth:

- POST /auth/register (self-register viewer role only)
- POST /auth/token (login)
- GET /me (current authenticated user)

Users (admin only):

- GET /users
- POST /users
- PATCH /users/{user_id}
- DELETE /users/{user_id}

Records:

- GET /records
- GET /records/{record_id}
- POST /records (admin only)
- PATCH /records/{record_id} (admin only)
- DELETE /records/{record_id} (admin only, soft delete)

Summary:

- GET /summary

Utility:

- GET /favicon.ico (returns 204 to avoid browser 404 noise)

## Record Filters and Pagination

Available query parameters for GET /records and GET /summary:

- start_date (YYYY-MM-DD)
- end_date (YYYY-MM-DD)
- category
- kind (income or expense)
- search (matches category and note)

Pagination (records only):

- page (default 1, min 1)
- page_size (default 20, max 100)

## Error Handling

The API uses standard HTTP error codes:

- 400: invalid request or business-rule violation
- 401: authentication failed or token invalid
- 403: role lacks permission
- 404: resource not found
- 409: conflict (for example, duplicate email)
- 422: request validation error from FastAPI/Pydantic

## Persistence Model

SQLite schema includes:

- users table
  - id, email (unique), password_hash, role, is_active, created_at, updated_at

- financial_records table
  - id, amount, kind, category, record_date, note, created_by
  - is_deleted, deleted_at for soft delete
  - created_at, updated_at

## Running Tests

Run all tests:

.venv\Scripts\python.exe -m pytest

Current tests verify:

- viewer cannot create records
- admin can create records and retrieve summary/list successfully

## Notes for Production Hardening

If you deploy this beyond a local/demo environment:

- set a strong FINANCE_JWT_SECRET
- use HTTPS
- move from SQLite to a managed relational database
- add refresh tokens and token revocation
- add request logging and metrics
- add stricter password policy and account lockout rules
- extend test suite (negative cases, authorization matrix, edge filters)

## Quick Troubleshooting

- 404 on /favicon.ico
  - harmless browser request; endpoint already returns 204 in this project

- Invalid credentials on login
  - ensure seeded admin values or your overridden env vars are correct

- No such table errors
  - restart app and ensure startup completed; schema initializes automatically
