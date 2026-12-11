from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.testing.router import router as testing_router

app = FastAPI(title="LegacyX AI API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(testing_router)

# Auto-mount Member 2 & Member 3 routers once merged into main
try:
    from backend.analysis.router import router as analysis_router
    app.include_router(analysis_router)
except ImportError:
    pass

try:
    from backend.agents.router import router as agents_router
    app.include_router(agents_router)
except ImportError:
    pass

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "LegacyX AI"}
