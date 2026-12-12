"""Chat endpoint for the local J.A.R.V.I.S API."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.chatbot import chat_with_jarvis

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)


@router.post("/chat")
async def chat_endpoint(payload: ChatRequest):
    try:
        return await chat_with_jarvis(payload.message)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Chat service unavailable: {type(exc).__name__}") from exc
