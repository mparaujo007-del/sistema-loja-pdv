"""ASGI entry point for the public store and the admin interface."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.security import get_signing_key
from app.database import PROJECT_DIR
from app.routes.auth import router as auth_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_signing_key()
    yield


app = FastAPI(title="Loja Online", version="0.2.0", lifespan=lifespan)
app.include_router(auth_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Never echo a password or a malformed request body in a 422 response.
    errors = [
        {key: error[key] for key in ("loc", "msg", "type")}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})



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
