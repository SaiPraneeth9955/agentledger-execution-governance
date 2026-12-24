import asyncio
from hashlib import sha256
import json
import time
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .domain import Request
from .runtime import Runtime


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    approve: bool


def create_app(runtime: Runtime, identities, frontend: Path | None = None):
    app = FastAPI(title="AgentLedger", version="0.1.0")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    security = HTTPBearer()

    def identity(auth: HTTPAuthorizationCredentials = Depends(security)):
        actor = identities.get(sha256(auth.credentials.encode()).hexdigest())
        if actor is None:
            raise HTTPException(401, "invalid credential")
        return actor

    @app.exception_handler(PermissionError)
    async def denied(request, error):
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "access denied"}, 403)

    @app.exception_handler(ValueError)
    async def conflict(request, error):
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "invalid operation"}, 409)

    @app.get("/session")
    def session(actor=Depends(identity)):
        return {"name": actor.name, "role": actor.role, "tenant": actor.tenant}

    @app.get("/runs")
    def runs(actor=Depends(identity)):
        return runtime.list_runs(actor)

    @app.post("/runs", status_code=201)
    def submit(body: Request, actor=Depends(identity)):
        return {"id": runtime.submit(actor, body)}

    @app.get("/runs/{id}")
    def inspect(id: str, actor=Depends(identity)):
        return runtime.report(actor, id)

    @app.post("/runs/{id}/execute")
    def execute(id: str, actor=Depends(identity)):
        return {"state": runtime.run(actor, id)}

    @app.post("/runs/{id}/control/{action}")
    def control(id: str, action: Literal["pause", "resume", "cancel"], actor=Depends(identity)):
        runtime.control(
            actor, id, {"pause": "paused", "resume": "queued", "cancel": "cancelled"}[action]
        )
        return {"action": action}

    @app.post("/runs/{id}/approvals/{approval}")
    def review(id: str, approval: str, body: Review, actor=Depends(identity)):
        return {"status": runtime.review(actor, id, approval, body.approve)}

    @app.post("/runs/{id}/recover")
    def recover(id: str, actor=Depends(identity)):
        return {"state": runtime.recover(actor, id)}

    @app.post("/runs/{id}/sandbox")
    def sandbox(id: str, actor=Depends(identity)):
        return runtime.replay(actor, id)

    @app.get("/runs/{id}/events")
    def stream(id: str, after: int = 0, actor=Depends(identity)):
        runtime.report(actor, id)

        async def feed():
            cursor = after
            end = time.monotonic() + 30
            while time.monotonic() < end:
                data = await asyncio.to_thread(runtime.report, actor, id)
                for event in data["events"]:
                    if event["seq"] > cursor:
                        cursor = event["seq"]
                        yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
                if data["run"]["state"] in ("completed", "failed", "blocked", "cancelled"):
                    break
                await asyncio.sleep(0.35)

        return StreamingResponse(
            feed(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    if frontend and frontend.is_dir():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="workbench")
    return app
