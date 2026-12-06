from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.migrations import run_migrations

from app.routers import (
    auth,
    documents,
    chat,
    conversations,
    cases,
    case_chat,
    case_evidence,
    case_timeline,
    case_tasks,
)


@asynccontextmanager
async def lifespan(app: FastAPI):

    run_migrations()

    Path(settings.upload_dir).mkdir(
        parents=True,
        exist_ok=True,
    )

    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Indian legal document research, "
        "case management and evidence integrity."
    ),
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:8000",
        "https://justice-ai-frontend.onrender.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# EXISTING MODULES

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(cases.router)
app.include_router(case_chat.router)
app.include_router(case_evidence.router)
app.include_router(case_timeline.router)

# NEW TASKS MODULE

app.include_router(case_tasks.router)


@app.get("/")
def root():

    return {
        "app": settings.app_name,
        "status": "running",
        "docs": "/docs",
    }


@app.get("/api/health")
def health():

    return {
        "status": "ok",
        "app": settings.app_name,
        "ai_configured": bool(
            settings.ai_api_key and settings.ai_model
        ),
    }