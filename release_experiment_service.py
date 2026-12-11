"""Explanatory entry point for the developer-tools release experiment."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from devtools_experiment.assignment import BuildEvent, ReleaseAssigner, ReleaseOperation
from devtools_experiment.infrai_client import InfraiClient, InfraiError


class AssignmentRequest(BaseModel):
    build: BuildEvent
    release: ReleaseOperation


app = FastAPI(title="Developer release experiment")
infrai = InfraiClient(base_url="https://api.infrai.cc")
assigner = ReleaseAssigner(infrai)


@app.post("/assign")
def assign_release(request: AssignmentRequest):
    try:
        return assigner.assign(request.build, request.release)
    except InfraiError as exc:
        client_status = exc.status_code if 400 <= exc.status_code < 500 else 502
        raise HTTPException(
            status_code=client_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Upstream request failed") from exc


@app.on_event("shutdown")
def close_client() -> None:
    infrai.close()

