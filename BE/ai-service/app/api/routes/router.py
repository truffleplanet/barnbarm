from fastapi import APIRouter

from .records_router import records_router
from .speech_router import speech_router

api_router = APIRouter()

api_router.include_router(router=speech_router)
api_router.include_router(router=records_router)
