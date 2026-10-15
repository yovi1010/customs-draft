"""FastAPI application factory."""

from fastapi import FastAPI

from docuai.api import auth, health


def create_app() -> FastAPI:
    app = FastAPI(title="DocuAI", version="0.1.0")
    app.include_router(health.router)
    app.include_router(auth.router)
    return app


app = create_app()
