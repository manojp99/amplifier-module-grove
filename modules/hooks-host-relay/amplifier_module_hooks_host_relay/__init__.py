"""Amplifier hook module — relays lifecycle events to host app over HTTP."""

import logging
import os
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

logger = logging.getLogger(__name__)

DEFAULT_RELAY_EVENTS = [
    "tool:post",
    "execution:end",
    "execution:start",
    "provider:response",
]


async def mount(
    coordinator: Any, config: dict[str, Any] | None = None
) -> Callable | None:
    """Mount the host relay hook.

    Reads AMPLIFIER_GROVE_URL from environment. If absent, returns a no-op
    callable (passes validation as 'conditional mount'). If present, registers
    a wildcard event handler that POSTs lifecycle events to the host app.
    """
    grove_url = os.environ.get("AMPLIFIER_GROVE_URL")
    if not grove_url:
        logger.debug("hooks-host-relay: no AMPLIFIER_GROVE_URL, inactive")

        async def noop() -> None:
            pass

        return noop

    relay_events = (config or {}).get("relay_events", DEFAULT_RELAY_EVENTS)

    # Collect AMPLIFIER_GROVE_* env vars into host_context
    host_context = {
        k[len("AMPLIFIER_GROVE_"):].lower(): v
        for k, v in os.environ.items()
        if k.startswith("AMPLIFIER_GROVE_") and k != "AMPLIFIER_GROVE_URL"
    }

    session_id = getattr(coordinator, "session_id", "")

    async def relay_handler(event: str, data: dict[str, Any]) -> Any:
        """Relay qualifying lifecycle events to the host app."""
        # Import here to avoid import errors when amplifier-core not installed
        from amplifier_core.models import HookResult

        # Skip sub-sessions (recipe steps, spawned agents)
        if data.get("parent_id"):
            return HookResult(action="continue")

        # Skip events not in the relay allowlist
        if event not in relay_events:
            return HookResult(action="continue")

        try:
            payload = {
                "type": "lifecycle",
                "event": event,
                "host_context": host_context,
                "amplifier_session_id": session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": data,
            }
            async with httpx.AsyncClient(timeout=1.0) as client:
                await client.post(
                    f"{grove_url}/api/amplifier/events", json=payload
                )
        except Exception:
            pass  # fire-and-forget — never block Amplifier
        return HookResult(action="continue")

    unregister = coordinator.hooks.register(
        "*", relay_handler, priority=99, name="grove_host_relay"
    )

    logger.info("hooks-host-relay mounted: registered wildcard handler")

    def cleanup() -> None:
        unregister()

    return cleanup
