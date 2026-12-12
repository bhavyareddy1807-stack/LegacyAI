"""LegacyX AI FastAPI entrypoint mounting analysis, agents, and testing routers."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.router import router as agents_router
from backend.analysis.router import router as analysis_router
from backend.testing.router import router as testing_router

app = FastAPI(
    title="LegacyX AI API",
    description="Legacy COBOL modernization, analysis, agentic migration, and testing API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router)
app.include_router(agents_router)
app.include_router(testing_router)


@app.get("/")
def root():
    return {
        "success": True,
        "message": "LegacyX AI backend is running",
    }


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "LegacyX AI"}
