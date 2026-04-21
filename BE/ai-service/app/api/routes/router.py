from fastapi import APIRouter
from .items_router import items_router

api_router = APIRouter()

api_router.include_router(router=items_router)
