"""Thin client for the Netra (OpenAI-compatible) endpoint.

* base URL  : https://api.netraruntime.com/v1
* model     : deepseek/deepseek-v4.1-flash:uncensored
* rate limit: 30 requests / minute (honoured with a simple throttle)

Every call should be logged so we can build ``ai_used`` + the dossier's
"Metode" section. Pass ``log=workspace.append_ai_usage``.
"""

from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from .config import Settings

AI_USED = (
    "deepseek/deepseek-v4.1-flash:uncensored via Netra "
    "(api.netraruntime.com)"
)


class NetraError(RuntimeError):
    pass


class NetraClient:
    def __init__(self, settings: Settings, *, timeout: float = 60.0) -> None:
        if not settings.netra_api_key:
            raise NetraError("NETRA_API_KEY is not set")
        self.settings = settings
        self._client = httpx.Client(
            base_url=settings.netra_base_url,
            timeout=timeout,
            headers={
                "Authorization": f"Bearer {settings.netra_api_key}",
                "Content-Type": "application/json",
            },
        )
        self._min_interval = 60.0 / settings.netra_rpm if settings.netra_rpm > 0 else 0.0
        self._last_call = 0.0

    def __enter__(self) -> "NetraClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        elapsed = time.monotonic() - self._last_call
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call = time.monotonic()

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        log: Callable[[dict], None] | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.settings.netra_model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        last_exc: Exception | None = None
        for attempt in range(3):
            self._throttle()
            try:
                resp = self._client.post("/chat/completions", json=payload)
                if resp.status_code == 429:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                if log is not None:
                    log(
                        {
                            "model": self.settings.netra_model,
                            "messages": messages,
                            "response": text,
                        }
                    )
                return text
            except httpx.HTTPError as exc:  # includes 5xx, timeouts
                last_exc = exc
                time.sleep(1.5 * (attempt + 1))

        raise NetraError(f"Netra request failed after retries: {last_exc}")
