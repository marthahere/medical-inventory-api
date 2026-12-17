from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from app import models  # noqa: F401  (has to be imported or the tables never get created)
from app.db import Base, engine
from app.errors import AppError, app_error_handler, validation_error_handler
from app.routes_auth import router as auth_router
from app.routes_supplies import router as supplies_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # creates any tables that don't exist yet when the app starts
    Base.metadata.create_all(engine)
    yield

app = FastAPI(title="Medical Inventory API", lifespan=lifespan)
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(auth_router)
app.include_router(supplies_router)

# render pings this to check the app is up
@app.get("/health")
def health():
    return {"status": "ok"}
