"""Minimal FastAPI application entry point for LegacyX-AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.router import router as agents_router

app = FastAPI(
    title="LegacyX-AI Backend",
    version="0.1.0",
    description="COBOL-to-Java modernization, review, and repair API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agents_router)


@app.get("/health")
def health_check() -> dict:
    """Basic health probe for local development."""
    return {"status": "ok"}
