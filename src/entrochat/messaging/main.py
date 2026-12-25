from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .connection_manager import ConnectionManager
from .database import Database
from .errors import ChatError
from .routes import router as api_router
from .websocket_routes import router as websocket_router


LOGGER = logging.getLogger("entrochat.messaging")


def create_app(database_url: str | None = None) -> FastAPI:
    database = Database(database_url)
    connection_manager = ConnectionManager()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        database.create_schema()
        yield
        await connection_manager.close_all()
        database.dispose()

    app = FastAPI(
        title="EntroChat Messaging Prototype",
        version="0.9.0",
        description="Research E2EE messaging prototype; not production-ready.",
        lifespan=lifespan,
    )
    
    # CORS middleware for frontend access
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3002", "http://127.0.0.1:3002", "http://localhost:*", "http://127.0.0.1:*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    app.state.database = database
    app.state.connection_manager = connection_manager
    app.include_router(api_router)
    app.include_router(websocket_router)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        # Note: reading request.body() here would consume it, so we skip logging in middleware
        response = await call_next(request)
        return response

    @app.exception_handler(ChatError)
    async def chat_error_handler(_request: Request, exc: ChatError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "detail": exc.detail}},
        )

    @app.get("/healthz")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app(os.getenv("ENTROCHAT_CHAT_DATABASE_URL"))
