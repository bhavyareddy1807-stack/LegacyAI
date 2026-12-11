
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.analysis.router import router as analysis_router

app = FastAPI(
    title="LegacyX AI",
    description="Legacy COBOL modernization and analysis API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router)


@app.get("/")
def root():
    return {
        "success": True,
        "message": "LegacyX AI backend is running",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}
