from fastapi import APIRouter

from app.api.v1 import (
    access,
    auth,
    conference,
    evaluations,
    exams,
    health,
    institutional,
    station_bank,
    stations,
    student_portal,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(access.router)
api_router.include_router(users.router)
api_router.include_router(exams.router)
api_router.include_router(stations.router)
api_router.include_router(station_bank.router)
api_router.include_router(evaluations.router)
api_router.include_router(conference.router)
api_router.include_router(student_portal.router)
api_router.include_router(institutional.router)
