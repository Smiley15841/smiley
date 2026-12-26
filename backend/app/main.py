from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.activity import router as activity_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.ai import router as ai_router
from app.api.routes.approvals import router as approvals_router
from app.api.routes.auth import router as auth_router
from app.api.routes.automation import router as automation_router
from app.api.routes.communications import router as communications_router
from app.api.routes.desktop import router as desktop_router
from app.api.routes.drive_tutor import router as drive_tutor_router
from app.api.routes.expanded_integrations import router as expanded_integrations_router
from app.api.routes.health import router as health_router
from app.api.routes.hub import router as hub_router
from app.api.routes.integrations import router as integrations_router
from app.api.routes.media import router as media_router
from app.api.routes.operator import router as operator_router
from app.api.routes.projects import router as projects_router
from app.api.routes.schedule import router as schedule_router
from app.api.routes.tasks import router as tasks_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Smiley API",
        version="0.1.0",
        description="Personal AI PA / Chief of Staff backend API",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(ai_router)
    app.include_router(projects_router)
    app.include_router(tasks_router)
    app.include_router(approvals_router)
    app.include_router(activity_router)
    app.include_router(integrations_router)
    app.include_router(communications_router)
    app.include_router(schedule_router)
    app.include_router(automation_router)
    app.include_router(desktop_router)
    app.include_router(expanded_integrations_router)
    app.include_router(analytics_router)
    app.include_router(drive_tutor_router)
    app.include_router(operator_router)
    app.include_router(hub_router)
    app.include_router(media_router)
    return app


app = create_app()
