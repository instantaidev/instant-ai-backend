from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import httpx
import redis.exceptions
import postgrest.exceptions

def add_exception_handlers(app: FastAPI):
    @app.exception_handler(httpx.RequestError)
    async def httpx_request_error_handler(request: Request, exc: httpx.RequestError):
        return JSONResponse(
            status_code=503,
            content={
                "error": "Service Unavailable",
                "message": "Failed to connect to the database or external service.",
                "details": str(exc)
            },
        )

    @app.exception_handler(redis.exceptions.ConnectionError)
    async def redis_connect_error_handler(request: Request, exc: redis.exceptions.ConnectionError):
        return JSONResponse(
            status_code=503,
            content={
                "error": "Service Unavailable",
                "message": "Failed to connect to the cache service (Redis).",
                "details": str(exc)
            },
        )

    @app.exception_handler(postgrest.exceptions.APIError)
    async def postgrest_api_error_handler(request: Request, exc: postgrest.exceptions.APIError):
        return JSONResponse(
            status_code=500,
            content={
                "error": "Database API Error",
                "message": exc.message,
                "details": exc.details
            },
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        return JSONResponse(
            status_code=400,
            content={
                "error": "Bad Request",
                "message": str(exc)
            },
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal Server Error",
                "message": "An unexpected error occurred.",
                "details": str(exc)
            },
        )
