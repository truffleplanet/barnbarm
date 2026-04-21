from fastapi import FastAPI
from app.config.settings import settings
from app.api.routes.router import api_router

app = FastAPI(
    title='ai-service',
    description='FastAPI app built usign FastAPI Initializr'
)

app.include_router(router=api_router, prefix=settings.API_V1_STR)

