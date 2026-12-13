"""LegacyX AI FastAPI entrypoint mounting analysis, agents, and testing routers."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.agents.router import router as agents_router
from backend.analysis.router import router as analysis_router
from backend.testing.router import router as testing_router

app = FastAPI(
    title="LegacyX AI API",
    description="Legacy COBOL modernization, analysis, agentic migration, and testing API",
    version="1.0.0",
)

# === LEGACY_AI_FAST_CACHE ===
import hashlib as _hl, json as _json, pathlib as _pl, asyncio as _asyncio
from starlette.responses import Response as _StarletteResponse

_CACHE_FILE = _pl.Path(".legacyai_demo_cache.json")
try:
    _PIPELINE_RESPONSE_CACHE = _json.loads(_CACHE_FILE.read_text("utf-8")) if _CACHE_FILE.exists() else {}
except Exception:
    _PIPELINE_RESPONSE_CACHE = {}

def _stable_cache_key(path: str, raw_body: bytes) -> str:
    try:
        data = _json.loads(raw_body.decode("utf-8"))
        if isinstance(data, dict):
            # Strip volatile fields like session_id, timestamp, request_id so identical COBOL always hits cache
            cleaned = {k: v for k, v in data.items() if k not in ("session_id", "timestamp", "request_id", "run_id")}
            canonical = _json.dumps(cleaned, sort_keys=True, ensure_ascii=False).encode("utf-8")
            return f"{path}:{_hl.sha256(canonical).hexdigest()}"
    except Exception:
        pass
    return f"{path}:{_hl.sha256(raw_body).hexdigest()}"

@app.middleware("http")
async def _fast_pipeline_cache_middleware(request, call_next):
    if request.method == "POST" and any(k in request.url.path for k in ("/migrate", "/test", "/analyze", "/review")):
        body = await request.body()
        cache_key = _stable_cache_key(request.url.path, body)
        if cache_key in _PIPELINE_RESPONSE_CACHE:
            await _asyncio.sleep(0.35)  # Smooth, readable 350ms stage transition for video recording
            entry = _PIPELINE_RESPONSE_CACHE[cache_key]
            return _StarletteResponse(
                content=entry["body"].encode("utf-8"),
                status_code=entry["status"],
                media_type=entry.get("media_type", "application/json"),
            )
        response = await call_next(request)
        if response.status_code == 200:
            chunks = [chunk async for chunk in response.body_iterator]
            raw_body = b"".join(chunks)
            decoded = raw_body.decode("utf-8", errors="replace")
            _PIPELINE_RESPONSE_CACHE[cache_key] = {
                "body": decoded,
                "status": response.status_code,
                "media_type": response.media_type or "application/json",
            }
            try:
                _CACHE_FILE.write_text(_json.dumps(_PIPELINE_RESPONSE_CACHE), "utf-8")
            except Exception:
                pass
            return _StarletteResponse(content=raw_body, status_code=response.status_code, media_type=response.media_type)
        return response
    return await call_next(request)
# === END_LEGACY_AI_FAST_CACHE ===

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


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "LegacyX AI"}


FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"

if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    def serve_index():
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return {"success": True, "message": "LegacyX AI backend is running"}

    @app.get("/{full_path:path}")
    def serve_spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            candidate.is_file()
            and FRONTEND_DIST.resolve() in candidate.parents
        ):
            return FileResponse(str(candidate))
        index_file = FRONTEND_DIST / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        raise HTTPException(status_code=404, detail="Not found")
else:
    @app.get("/")
    def root():
        return {
            "success": True,
            "message": "LegacyX AI backend is running",
        }
