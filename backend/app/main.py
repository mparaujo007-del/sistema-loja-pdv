"""ASGI entry point for the public store and the admin interface."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import PROJECT_DIR

app = FastAPI(title="Loja Online", version="0.1.0")

for section in ("store", "admin"):
    app.mount(
        f"/{section}",
        StaticFiles(directory=PROJECT_DIR / "frontend" / section, html=True),
        name=section,
    )

app.mount(
    "/uploads/products",
    StaticFiles(directory=PROJECT_DIR / "uploads" / "products"),
    name="product_images",
)
