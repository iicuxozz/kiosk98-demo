"""
web_app.py — FastAPI Web App server for KIOSK 98 Telegram Mini App.

Serves:
  - /api/drops       — list of all drops (active first, then archived)
  - /api/drop/{id}   — single drop details
  - /api/gallery     — gallery of poster images
  - /health          — health check endpoint
  - /                — HTML Web App (Telegram Mini App)
  - /static/...      — static assets (images, CSS, JS)
"""
import logging
import os
from datetime import datetime
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Dict, Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger(__name__)

from db import BotDB
from constants import PRODUCT_PRICE

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMP_DIR = BASE_DIR / "temp"
PRINTS_DIR = BASE_DIR / "prints"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    STATIC_DIR.mkdir(exist_ok=True)
    TEMP_DIR.mkdir(exist_ok=True)
    PRINTS_DIR.mkdir(exist_ok=True)
    yield


app = FastAPI(title="KIOSK 98 Web App", lifespan=lifespan)

# Mount static dirs
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _get_db() -> BotDB:
    """Get database instance."""
    return BotDB()


@app.get("/health")
async def health_check() -> JSONResponse:
    """Health check endpoint for monitoring and uptime checks.
    
    Returns:
        JSON with status, timestamp, and database connectivity info.
    """
    try:
        db = _get_db()
        # Quick DB check
        db.get_total_stats()
        db_status = "connected"
    except Exception as e:
        logger.error(f"Health check DB error: {e}")
        db_status = "error"
    
    return JSONResponse(content={
        "status": "ok" if db_status == "connected" else "degraded",
        "timestamp": datetime.now().isoformat(),
        "database": db_status,
        "version": os.getenv("VERSION", "3.0"),
    })


@app.get("/api/stats")
async def api_stats() -> JSONResponse:
    """Get public statistics."""
    try:
        db = _get_db()
        users, orders = db.get_total_stats()
        revenue = db.get_revenue()
        active_drops = 1 if db.get_active_drop() else 0
        
        return JSONResponse(content={
            "total_users": users,
            "total_orders": orders,
            "total_revenue": revenue,
            "active_drops": active_drops,
        })
    except Exception as e:
        logger.error(f"Stats endpoint error: {e}")
        return JSONResponse(content={"error": "Failed to fetch stats"}, status_code=500)


@app.get("/api/drops")
async def api_drops():
    """All drops: active first, then archived."""
    db = _get_db()
    active = db.get_active_drop()
    archived = db.get_archived_drops(limit=50)
    price = db.get_price() or PRODUCT_PRICE

    drops = []
    for d in archived:
        did, print_file, is_active, sold, limit_count = d
        full = db.get_drop_full(did)
        desc = full[5] if full else ""
        color = full[6] if full else "white"
        meta = db.get_design_meta(print_file)

        drops.append({
            "id": did,
            "print_file": print_file,
            "description": desc,
            "color": color,
            "sold": sold,
            "limit": limit_count,
            "is_active": is_active == 1,
            "price": price,
            "brand_line": meta[1] if meta else None,
            "ai_style": meta[0] if meta else None,
            "quality_score": meta[2] if meta else 0,
        })

    return JSONResponse(content={"drops": drops})


@app.get("/api/drop/{drop_id}")
async def api_drop(drop_id: int):
    """Single drop details."""
    db = _get_db()
    full = db.get_drop_full(drop_id)
    if not full:
        return JSONResponse(content={"error": "Drop not found"}, status_code=404)

    did, print_file, sold, limit_count, is_active, desc, color = full
    price = db.get_price() or PRODUCT_PRICE
    meta = db.get_design_meta(print_file)

    return JSONResponse(content={
        "id": did,
        "print_file": print_file,
        "description": desc,
        "color": color,
        "sold": sold,
        "limit": limit_count,
        "is_active": is_active == 1,
        "price": price,
        "brand_line": meta[1] if meta else None,
        "ai_style": meta[0] if meta else None,
        "quality_score": meta[2] if meta else 0,
    })


@app.get("/api/gallery")
async def api_gallery():
    """List of poster/print images available in temp/."""
    images = []
    if TEMP_DIR.exists():
        images = [
            {"name": f.name, "url": f"/prints/{f.name}"}
            for f in sorted(TEMP_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
            if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and not f.name.startswith(".")
        ]
    return JSONResponse(content={"images": images[:30]})


@app.get("/prints/{filename}")
async def serve_print(filename: str):
    """Serve print/poster images safely."""
    # Path traversal protection
    safe_name = Path(filename).name
    for d in [TEMP_DIR, PRINTS_DIR]:
        candidate = d / safe_name
        if candidate.exists() and candidate.resolve().is_relative_to(d.resolve()):
            return FileResponse(str(candidate))
    return JSONResponse(content={"error": "Not found"}, status_code=404)


@app.get("/", response_class=HTMLResponse)
async def index():
    """Main Web App page."""
    html_path = STATIC_DIR / "index.html"
    if html_path.exists():
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>KIOSK 98</h1><p>Static files not found.</p>")
