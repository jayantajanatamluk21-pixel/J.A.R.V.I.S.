from fastapi import APIRouter
from backend.services.model import ollama_status

router = APIRouter(tags=["model"])


@router.get("/model/status")
async def model_status():
    return await ollama_status()
