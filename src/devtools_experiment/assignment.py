"""Domain decision: assign a developer build to a stable release cohort."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, Field

from .infrai_client import InfraiClient


class BuildEvent(BaseModel):
    build_id: str
    developer_user_id: str
    repository: str
    commit_sha: str


class ReleaseOperation(BaseModel):
    experiment_key: str
    treatment_percent: int = Field(ge=0, le=100)
    control_release: str
    treatment_release: str


class DeveloperDiagnostic(BaseModel):
    severity: Literal["info", "warning"]
    code: str
    message: str


class AssignmentResult(BaseModel):
    build_id: str
    developer_user_id: str
    developer_name: str | None
    experiment_key: str
    cohort: Literal["control", "treatment"]
    release: str
    bucket: int
    flag_value: str
    diagnostics: list[DeveloperDiagnostic]


def stable_bucket(experiment_key: str, developer_user_id: str) -> int:
    identity = f"{experiment_key}:{developer_user_id}".encode("utf-8")
    return int.from_bytes(hashlib.sha256(identity).digest()[:8], "big") % 100


class ReleaseAssigner:
    def __init__(self, infrai: InfraiClient) -> None:
        self.infrai = infrai

    def assign(self, build: BuildEvent, operation: ReleaseOperation) -> AssignmentResult:
        user = self.infrai.get_user(build.developer_user_id)
        flag = self.infrai.get_flag_value(operation.experiment_key)
        flag_value = str(flag.get("value", "enabled"))
        bucket = stable_bucket(operation.experiment_key, user["user_id"])
        treatment = flag_value == "enabled" and bucket < operation.treatment_percent
        cohort = "treatment" if treatment else "control"
        release = operation.treatment_release if treatment else operation.control_release
        diagnostic = DeveloperDiagnostic(
            severity="info",
            code="EXPERIMENT_ASSIGNED",
            message=f"Build {build.build_id} uses {release} in bucket {bucket}.",
        )
        return AssignmentResult(
            build_id=build.build_id,
            developer_user_id=user["user_id"],
            developer_name=user.get("name"),
            experiment_key=operation.experiment_key,
            cohort=cohort,
            release=release,
            bucket=bucket,
            flag_value=flag_value,
            diagnostics=[diagnostic],
        )

