if __name__ == "__main__":
    import os
    import sys
    from pathlib import Path

    project_root = Path(__file__).resolve().parents[2]
    os.chdir(project_root)
    sys.path.insert(0, str(project_root))

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes import auth, documents, health, provider_settings, search
from backend.app.auth.service import AuthService
from backend.app.config import get_settings
from backend.app.db.mongo import MongoStore
from backend.app.db.provider_settings_repository import ProviderSettingsRepository
from backend.app.db.repository import DocumentRepository
from backend.app.db.user_repository import SessionRepository, UserRepository
from backend.app.jobs.queue import DocumentQueue
from backend.app.security.crypto import SecretCipher
from backend.app.services.provider_service import ProviderFactory, UserProviderService
from backend.app.services.provider_settings_service import ProviderSettingsService
from backend.app.services.rate_limiter import RateLimiter
from backend.app.api.routes.documents import _public_record


def create_app(*, provider_factory: ProviderFactory | None = None) -> FastAPI:
    settings = get_settings()
    store = MongoStore(settings)
    repository = DocumentRepository(store)
    store.ensure_indexes()
    users = UserRepository(store)
    sessions = SessionRepository(store)
    auth_service = AuthService(users, sessions, settings)
    cipher = SecretCipher(settings.app_encryption_key)
    rate_limiter = RateLimiter(store, settings)
    provider_settings_repository = ProviderSettingsRepository(store)
    provider_settings_service = ProviderSettingsService(
        settings,
        provider_settings_repository,
        cipher,
        rate_limiter,
    )
    provider_service = UserProviderService(
        settings,
        provider_settings_repository,
        cipher,
        rate_limiter,
        factory=provider_factory,
    )
    queue = DocumentQueue(repository, settings, provider_service)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await queue.start()
        yield
        await queue.stop()
        store.close()

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.store = store
    app.state.repository = repository
    app.state.queue = queue
    app.state.users = users
    app.state.sessions = sessions
    app.state.auth_service = auth_service
    app.state.cipher = cipher
    app.state.rate_limiter = rate_limiter
    app.state.provider_settings_repository = provider_settings_repository
    app.state.provider_settings_service = provider_settings_service
    app.state.provider_service = provider_service
    app.state.serialize_record = _public_record
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix=settings.api_prefix)
    app.include_router(auth.router, prefix=settings.api_prefix)
    app.include_router(documents.router, prefix=settings.api_prefix)
    app.include_router(search.router, prefix=settings.api_prefix)
    app.include_router(provider_settings.router, prefix=settings.api_prefix)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)