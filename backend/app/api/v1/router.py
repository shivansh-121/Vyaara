"""Aggregate API v1 router."""

from fastapi import APIRouter

from app.api.v1 import (
    ai,
    auth,
    crm,
    customs,
    documents,
    enquiries,
    finance,
    master,
    notifications,
    pricing,
    reports,
    settings,
    shipments,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(settings.router)
api_router.include_router(master.router)
api_router.include_router(crm.router)
api_router.include_router(enquiries.router)
api_router.include_router(pricing.router)
api_router.include_router(shipments.router)
api_router.include_router(documents.router)
api_router.include_router(customs.router)
api_router.include_router(finance.router)
api_router.include_router(reports.router)
api_router.include_router(notifications.router)
api_router.include_router(ai.router)
