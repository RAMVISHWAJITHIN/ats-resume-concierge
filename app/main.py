"""ASGI entrypoint for the public web application."""

from app.api import app

__all__ = ["app"]
