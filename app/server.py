from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agent.graph import LocalActivityAgent
from app.tools.schemas import to_dict


class PlanRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户自然语言目标")
    user_id: str = Field("user_ming", description="Mock 用户 ID")


class ExecuteRequest(PlanRequest):
    recipient: Optional[str] = Field(None, description="计划接收人")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Weekend4Go Local Activity Agent",
        version="0.2.0",
        description="周末短时本地活动规划与执行 Agent API",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", tags=["meta"])
    def index() -> Dict[str, Any]:
        return {
            "name": "Weekend4Go",
            "frontend": "uni-app",
            "backend": "FastAPI",
            "endpoints": ["/health", "/api/plan", "/api/execute"],
        }

    @app.get("/health", tags=["meta"])
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/plan", tags=["agent"])
    def plan_activity(payload: PlanRequest) -> Dict[str, Any]:
        try:
            agent = LocalActivityAgent()
            itinerary = agent.plan(payload.message, user_id=payload.user_id)
            return to_dict(itinerary)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/execute", tags=["agent"])
    def execute_activity(payload: ExecuteRequest) -> Dict[str, Any]:
        try:
            agent = LocalActivityAgent()
            itinerary = agent.plan(payload.message, user_id=payload.user_id)
            execution = agent.execute(itinerary, recipient=payload.recipient)
            return {"plan": to_dict(itinerary), "execution": to_dict(execution)}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.server:app", host="127.0.0.1", port=8000, reload=False)

