"""Twiggy Genie FastAPI application (M0/M1 foundation)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.routing import Mount, Route

from app.config import get_settings
from app.database import check_db_connection, get_db
from app.mcp_server import mcp_asgi_app, mcp_server
from app.models import Dish, Restaurant
from app.routers import auth, cart, chat, eval as eval_router, orders, profile, restaurants
from app.services.guardrails import GuardrailViolation

cfg = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Start the official MCP Streamable HTTP session manager inside FastAPI's lifespan.
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title=cfg.app_name,
    version=cfg.app_version,
    description="Order food from any AI assistant over MCP (India AI Open Round 2).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(GuardrailViolation)
def handle_guardrail_violation(_request: Request, exc: GuardrailViolation) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.code,
            "detail": exc.message,
            "details": exc.details,
        },
    )


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(eval_router.router)
app.include_router(restaurants.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(chat.router)

# Mount official MCP Streamable HTTP server at /mcp (both /mcp and /mcp/ without 307 redirect)
app.router.routes.append(Route("/mcp", endpoint=mcp_asgi_app, methods=["GET", "POST", "DELETE", "OPTIONS"]))
app.router.routes.append(Mount("/mcp", app=mcp_asgi_app))


@app.get("/")
def root() -> dict:
    return {
        "service": cfg.app_name,
        "version": cfg.app_version,
        "status": "ok",
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    """Health check reporting DB connectivity and catalog row counts (no secrets exposed)."""
    db_ok = check_db_connection(db.get_bind())
    restaurant_count = db.scalar(select(func.count(Restaurant.id))) or 0
    dish_count = db.scalar(select(func.count(Dish.id))) or 0
    return {
        "status": "ok" if db_ok else "degraded",
        "database_connected": db_ok,
        "database_target": get_settings().masked_database_url(),
        "restaurants_count": restaurant_count,
        "dishes_count": dish_count,
    }
