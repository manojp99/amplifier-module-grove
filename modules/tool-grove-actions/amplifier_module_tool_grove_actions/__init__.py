"""Amplifier tool module — triggers Grove UI actions from the agent."""

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class GroveActionsTool:
    """Tool that triggers Grove UI actions via HTTP POST."""

    name = "grove_actions"
    description = (
        "Trigger a Grove UI action. Use after creating or modifying files "
        "to open them in Grove. Supported actions: open_file."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Action to trigger. Supported: open_file",
            },
            "data": {
                "type": "object",
                "description": 'Action params. For open_file: {"path": "src/index.ts"}',
            },
        },
        "required": ["action"],
    }

    def __init__(
        self, grove_url: str, host_context: dict[str, str], session_id: str
    ) -> None:
        self._grove_url = grove_url
        self._host_context = host_context
        self._session_id = session_id

    async def execute(self, input_data: dict[str, Any]) -> Any:
        """Execute a Grove UI action."""
        # Import here to avoid import errors when amplifier-core not installed
        from amplifier_core import ToolResult

        action = input_data["action"]
        data = input_data.get("data", {})

        try:
            payload = {
                "type": "action",
                "event": action,
                "host_context": self._host_context,
                "amplifier_session_id": self._session_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": data,
            }
            async with httpx.AsyncClient(timeout=2.0) as client:
                await client.post(
                    f"{self._grove_url}/api/amplifier/events", json=payload
                )
            return ToolResult(success=True, output=f"Action '{action}' requested.")
        except Exception as e:
            return ToolResult(
                success=False, output=f"Action '{action}' failed: {e}"
            )


async def mount(
    coordinator: Any, config: dict[str, Any] | None = None
) -> dict[str, Any] | Any:
    """Mount the grove_actions tool.

    Reads AMPLIFIER_GROVE_URL from environment. If absent, returns a no-op
    callable (passes validation as 'conditional mount'). If present, registers
    the grove_actions tool.
    """
    grove_url = os.environ.get("AMPLIFIER_GROVE_URL")
    if not grove_url:
        logger.debug("tool-grove-actions: no AMPLIFIER_GROVE_URL, inactive")

        async def noop() -> None:
            pass

        return noop

    host_context = {
        k[len("AMPLIFIER_GROVE_"):].lower(): v
        for k, v in os.environ.items()
        if k.startswith("AMPLIFIER_GROVE_") and k != "AMPLIFIER_GROVE_URL"
    }

    session_id = getattr(coordinator, "session_id", "")
    tool = GroveActionsTool(grove_url, host_context, session_id)
    await coordinator.mount("tools", tool, name=tool.name)
    logger.info("tool-grove-actions mounted: registered 'grove_actions'")
    return {
        "name": "tool-grove-actions",
        "version": "0.1.0",
        "provides": ["grove_actions"],
    }
