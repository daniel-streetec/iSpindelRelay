"""HTTP forwarding of readings to Grainfather."""

import logging
import time
from dataclasses import dataclass

import httpx

log = logging.getLogger("ispindel.forwarder")

MAX_RESPONSE_CHARS = 2000


@dataclass
class ForwardResult:
    status: str          # ok | error
    http: int | None
    ms: int
    response: str


class Forwarder:
    """Posts the (converted) iSpindel payload to the Grainfather endpoint."""

    def __init__(self, url: str, timeout: float, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def forward(self, body: bytes, content_type: str | None) -> ForwardResult:
        started = time.perf_counter()
        headers = {"Content-Type": content_type or "application/json"}
        try:
            resp = await self._client.post(self.url, content=body, headers=headers)
        except httpx.HTTPError as exc:
            ms = round((time.perf_counter() - started) * 1000)
            log.warning("Forward failed after %d ms: %r", ms, exc)
            return ForwardResult("error", None, ms, f"{type(exc).__name__}: {exc}")
        ms = round((time.perf_counter() - started) * 1000)
        status = "ok" if resp.is_success else "error"
        log.info("Forwarded to Grainfather: HTTP %d in %d ms", resp.status_code, ms)
        return ForwardResult(status, resp.status_code, ms, resp.text[:MAX_RESPONSE_CHARS])


def mask_url(url: str) -> str:
    """Hide the device token in /iot/<token>/ispindel for display."""
    parts = url.split("/")
    for i, part in enumerate(parts):
        if i > 0 and parts[i - 1] == "iot" and len(part) > 8:
            parts[i] = part[:4] + "…" + part[-4:]
    return "/".join(parts)
