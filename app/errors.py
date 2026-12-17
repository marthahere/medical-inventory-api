from fastapi.responses import JSONResponse

class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.field = field

def error_body(code: str, message: str, field: str | None = None) -> dict:
    body = {"error": code, "message": message}
    if field:
        body["field"] = field
    return body

async def app_error_handler(request, exc: AppError):
    return JSONResponse(
        status_code=exc.status,
        content=error_body(exc.code, exc.message, exc.field),
    )

# fastapi's default validation error is a pain to read
# this keeps just the first problem and names the field it came from
async def validation_error_handler(request, exc):
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"] if part != "body")
    return JSONResponse(
        status_code=422,
        content=error_body("invalid_input", first["msg"], field or None),
    )
