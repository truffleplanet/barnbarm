from fastapi import APIRouter

from .conversation_router import conversation_router
from .pronunciation_router import pronunciation_router
from .speech_router import speech_router

api_router = APIRouter()

api_router.include_router(router=speech_router)
api_router.include_router(router=conversation_router)
api_router.include_router(router=pronunciation_router)
