from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.database import init_db, open_connection
from app.schemas import (
    LoginRequest,
    MessageResponse,
    RecordCreate,
    RecordListResponse,
    RecordOut,
    RecordUpdate,
    Role,
    SummaryResponse,
    TokenResponse,
    UserCreate,
    UserPublic,
    UserUpdate,
)
from app.security import create_access_token, decode_access_token
from app.services import (
    authenticate_user,
    create_record,
    create_user,
    deactivate_user,
    ensure_default_admin,
    get_record,
    get_user_by_id,
    list_records,
    list_users,
    summary,
    update_record,
    update_user,
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_db(request: Request):
    settings: Settings = request.app.state.settings
    with open_connection(settings.db_path) as connection:
        yield connection


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    connection=Depends(get_db),
):
    settings: Settings = request.app.state.settings
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    try:
        payload = decode_access_token(credentials.credentials, settings.jwt_secret, settings.jwt_algorithm)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc

    subject = payload.get("sub")
    if subject is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    user = get_user_by_id(connection, int(subject))
    if user is None or not user["is_active"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or missing user")
    return user


def require_roles(*roles: Role):
    def dependency(current_user=Depends(get_current_user)):
        if current_user["role"] not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return current_user

    return dependency


def create_app(db_path: str | Path | None = None) -> FastAPI:
    settings = get_settings()
    if db_path is not None:
        settings = Settings(
            db_path=Path(db_path),
            jwt_secret=settings.jwt_secret,
            jwt_algorithm=settings.jwt_algorithm,
            access_token_minutes=settings.access_token_minutes,
            admin_email=settings.admin_email,
            admin_password=settings.admin_password,
        )

    init_db(settings.db_path)
    with open_connection(settings.db_path) as connection:
        ensure_default_admin(connection, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db(settings.db_path)
        with open_connection(settings.db_path) as connection:
            ensure_default_admin(connection, settings)
        yield

    app = FastAPI(
        title="Finance Data Processing API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.get("/health", response_model=MessageResponse)
    def health_check():
        return {"message": "ok"}

    @app.get("/favicon.ico", include_in_schema=False, status_code=status.HTTP_204_NO_CONTENT)
    def favicon() -> Response:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/auth/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
    def register(payload: UserCreate, connection=Depends(get_db)):
        if payload.role != "viewer":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Self-registration is limited to viewer accounts")
        return create_user(connection, payload)

    @app.post("/auth/token", response_model=TokenResponse)
    def login(payload: LoginRequest, request: Request, connection=Depends(get_db)):
        settings: Settings = request.app.state.settings
        user = authenticate_user(connection, payload.email, payload.password)
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        token = create_access_token(user, settings.jwt_secret, settings.jwt_algorithm, settings.access_token_minutes)
        return {"access_token": token, "token_type": "bearer"}

    @app.get("/me", response_model=UserPublic)
    def me(current_user=Depends(get_current_user)):
        return current_user

    @app.get("/users", response_model=list[UserPublic])
    def get_users(_: dict = Depends(require_roles("admin")), connection=Depends(get_db)):
        return list_users(connection)

    @app.post("/users", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
    def create_user_route(
        payload: UserCreate,
        _: dict = Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        return create_user(connection, payload)

    @app.patch("/users/{user_id}", response_model=UserPublic)
    def update_user_route(
        user_id: int,
        payload: UserUpdate,
        _: dict = Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        return update_user(connection, user_id, payload)

    @app.delete("/users/{user_id}", response_model=MessageResponse)
    def deactivate_user_route(
        user_id: int,
        current_user=Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        if current_user["id"] == user_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Admins cannot deactivate themselves")
        deactivate_user(connection, user_id)
        return {"message": "User deactivated"}

    @app.get("/records", response_model=RecordListResponse)
    def get_records(
        start_date: str | None = None,
        end_date: str | None = None,
        category: str | None = None,
        kind: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
        _: dict = Depends(require_roles("viewer", "analyst", "admin")),
        connection=Depends(get_db),
    ):
        page = max(page, 1)
        page_size = min(max(page_size, 1), 100)
        return list_records(
            connection,
            {
                "start_date": start_date,
                "end_date": end_date,
                "category": category,
                "kind": kind,
                "search": search,
            },
            page,
            page_size,
        )

    @app.get("/records/{record_id}", response_model=RecordOut)
    def get_record_route(
        record_id: int,
        _: dict = Depends(require_roles("viewer", "analyst", "admin")),
        connection=Depends(get_db),
    ):
        record = get_record(connection, record_id)
        if record is None or record["is_deleted"]:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found")
        return record

    @app.post("/records", response_model=RecordOut, status_code=status.HTTP_201_CREATED)
    def create_record_route(
        payload: RecordCreate,
        current_user=Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        return create_record(connection, current_user["id"], payload)

    @app.patch("/records/{record_id}", response_model=RecordOut)
    def update_record_route(
        record_id: int,
        payload: RecordUpdate,
        _: dict = Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        return update_record(connection, record_id, payload)

    @app.delete("/records/{record_id}", response_model=MessageResponse)
    def delete_record_route(
        record_id: int,
        _: dict = Depends(require_roles("admin")),
        connection=Depends(get_db),
    ):
        from app.services import delete_record

        delete_record(connection, record_id)
        return {"message": "Record deleted"}

    @app.get("/summary", response_model=SummaryResponse)
    def summary_route(
        start_date: str | None = None,
        end_date: str | None = None,
        category: str | None = None,
        kind: str | None = None,
        search: str | None = None,
        _: dict = Depends(require_roles("viewer", "analyst", "admin")),
        connection=Depends(get_db),
    ):
        return summary(
            connection,
            {
                "start_date": start_date,
                "end_date": end_date,
                "category": category,
                "kind": kind,
                "search": search,
            },
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
