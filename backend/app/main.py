from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.datasets import router as datasets_router
from app.api.routes.health import router as health_router
from app.api.routes.guidelines import router as guidelines_router
from app.api.routes.projects import router as projects_router
from app.api.routes.annotations import router as annotations_router
from app.api.routes.quality import router as quality_router
from app.api.routes.adjudication import router as adjudication_router
from app.api.routes.governance import router as governance_router
from app.api.routes.workspaces import router as workspaces_router
from app.core.config import settings


app = FastAPI(
    title=settings.app_name,
    description=(
        "QueueSure - Customer Support Intent "
        "Annotation and Dataset Quality Platform"
    ),
    version="0.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "apikey"],
)

app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(datasets_router, prefix=settings.api_v1_prefix)
app.include_router(guidelines_router, prefix=settings.api_v1_prefix)
app.include_router(projects_router, prefix=settings.api_v1_prefix)
app.include_router(annotations_router, prefix=settings.api_v1_prefix)
app.include_router(quality_router, prefix=settings.api_v1_prefix)
app.include_router(adjudication_router, prefix=settings.api_v1_prefix)
app.include_router(governance_router, prefix=settings.api_v1_prefix)
app.include_router(workspaces_router, prefix=settings.api_v1_prefix)


@app.get("/")
def root():
    return {
        "message": "Welcome to QueueSure API",
        "docs": "/docs",
        "health": f"{settings.api_v1_prefix}/health",
    }
