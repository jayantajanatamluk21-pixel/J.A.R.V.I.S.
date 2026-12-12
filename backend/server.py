from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.chat import router as chat_router
from backend.api.health import router as health_router
from backend.api.model_status import router as model_router
from backend.config import settings

app = FastAPI(
    title="J.A.R.V.I.S Intelligence API",
    version="1.0.0",
    description="JARVIS local intelligence backend powered by Ollama (Qwen + Gemma)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(model_router, prefix="/api")
app.include_router(chat_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "name": settings.assistant_name,
        "status": "online",
        "primary_model": settings.ollama_model,
        "fallback_model": settings.ollama_fallback_model,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.server:app", host="127.0.0.1", port=8000, reload=False)
