from fastapi import APIRouter
from .test_router import test_router

api_router = APIRouter()

api_router.include_router(router=test_router)
