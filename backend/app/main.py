from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app import __version__
from app.bootstrap import bootstrap
from app.config import get_settings
from app.database import engine
from app.routers import audit, auth, catalog, data, policies, users

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    bootstrap()
    yield


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_id(request: Request, call_next):
    identifier = str(uuid4())
    request.state.request_id = identifier
    response = await call_next(request)
    response.headers["X-Request-ID"] = identifier
    return response


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(catalog.router)
app.include_router(policies.router)
app.include_router(data.router)
app.include_router(audit.router)

@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="База данных недоступна") from exc
    return {"status": "ok", "version": __version__, "database": "connected"}
