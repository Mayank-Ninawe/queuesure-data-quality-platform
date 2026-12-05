import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import check_database_connection


logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():

    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@router.get("/health/db")
def database_health_check():

    try:
        database_ok = check_database_connection()

        if not database_ok:
            raise RuntimeError(
                "Database returned an unexpected result."
            )

        return {
            "status": "ok",
            "database": "reachable",
        }

    except (SQLAlchemyError, RuntimeError):
        logger.exception(
            "Database health check failed."
        )

        raise HTTPException(
            status_code=503,
            detail="Database is unavailable.",
        )