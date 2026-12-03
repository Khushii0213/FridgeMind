import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import commerce, core, kitchen, vision
from .core import Db


app = FastAPI(
    title="FridgeMind API",
    description="Private household inventory, scan history, recipes and demonstration shopping.",
    version="1.0.0",
)
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
           if origin.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
app.include_router(core.router)
app.include_router(kitchen.router)
app.include_router(commerce.commerce_router)
app.include_router(vision.vision_router)


@app.get("/api/health", tags=["Health"])
def health(db: Db):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}
