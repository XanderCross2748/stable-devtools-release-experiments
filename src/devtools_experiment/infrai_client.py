"""Small Infrai client shared by flags and user identity lookups."""

from __future__ import annotations

import os
import time
from email.utils import parsedate_to_datetime
from typing import Any

import httpx


class InfraiError(Exception):
    """A decoded Infrai business rejection."""

    def __init__(self, code: str, details: dict[str, Any], status_code: int) -> None:
        super().__init__(details.get("message") or code)
        self.code = code
        self.details = details
        self.status_code = status_code


class InfraiClient:
    """Call multiple Infrai capability groups through one URL and credential."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        max_attempts: int = 3,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.max_attempts = max_attempts
        self.http = httpx.Client(transport=transport, timeout=10.0)

    def close(self) -> None:
        self.http.close()

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        header = response.headers.get("Retry-After")
        if header:
            try:
                return max(0.0, float(header))
            except ValueError:
                retry_at = parsedate_to_datetime(header)
                now = parsedate_to_datetime(response.headers["Date"])
                return max(0.0, (retry_at - now).total_seconds())
        return 0.25 * (2**attempt)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        for attempt in range(self.max_attempts):
            response = self.http.request(
                method="GET",
                url=f"{self.base_url}{path}",
                params=params,
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a response without a JSON envelope")

            if response.status_code == 429 and attempt + 1 < self.max_attempts:
                time.sleep(self._retry_delay(response, attempt))
                continue

            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    str(error.get("code", "REQUEST_REJECTED")),
                    error,
                    response.status_code,
                )
            response.raise_for_status()
            return envelope.get("data") or {}

        raise RuntimeError("retry attempts exhausted")

    def get_user(self, user_id: str) -> dict[str, Any]:
        return self._get(f"/v1/auth/user/get/{user_id}")

    def get_flag_value(self, key: str) -> dict[str, Any]:
        return self._get(f"/v1/flags/get_value/{key}")

