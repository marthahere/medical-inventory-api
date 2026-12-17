import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from app import models  # noqa: F401  (has to be imported or the tables never get created)
from app.db import Base, engine
from app.errors import AppError, app_error_handler, validation_error_handler
from app.routes_auth import router as auth_router
from app.routes_supplies import router as supplies_router
from app.routes_imports import router as imports_router
from app.worker import worker_loop

@asynccontextmanager
async def lifespan(app: FastAPI):
    # creates any tables that don't exist yet when the app starts
    Base.metadata.create_all(engine)
    # the import worker lives in a thread inside this same service
    stop = threading.Event()
    threading.Thread(target=worker_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()

app = FastAPI(title="Medical Inventory API", lifespan=lifespan)
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(auth_router)
app.include_router(supplies_router)
app.include_router(imports_router)

# render pings this to check the app is up
@app.get("/health")
def health():
    return {"status": "ok"}

# the root url has nothing on it so this sends people to the docs
@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")
