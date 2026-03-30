"""
Aggregate all v1 route modules.
"""

from fastapi import APIRouter

from api.v1 import chat, documents, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
