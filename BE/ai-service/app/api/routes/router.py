from fastapi import APIRouter

from .speech_router import speech_router

api_router = APIRouter()

api_router.include_router(router=speech_router)
