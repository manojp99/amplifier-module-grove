"""Tests for tool-grove-actions module."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import sys
from types import ModuleType

# Create mock amplifier_core
mock_amplifier_core = ModuleType("amplifier_core")


class MockToolResult:
    def __init__(self, success=True, output=""):
        self.success = success
        self.output = output


mock_amplifier_core.ToolResult = MockToolResult
sys.modules["amplifier_core"] = mock_amplifier_core

from amplifier_module_tool_grove_actions import GroveActionsTool, mount


@pytest.fixture
def coordinator():
    c = MagicMock()
    c.mount = AsyncMock()
    c.session_id = "test-session-456"
    return c


@pytest.mark.asyncio
async def test_mount_returns_noop_callable_when_grove_url_absent(
    coordinator, monkeypatch
):
    """When AMPLIFIER_GROVE_URL is not set, mount() returns a callable (not None)."""
    monkeypatch.delenv("AMPLIFIER_GROVE_URL", raising=False)
    result = await mount(coordinator)
    assert callable(result)
    coordinator.mount.assert_not_called()


@pytest.mark.asyncio
async def test_mount_registers_tool_when_grove_url_present(
    coordinator, monkeypatch
):
    """When AMPLIFIER_GROVE_URL is set, mount() registers the tool."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    result = await mount(coordinator)
    assert isinstance(result, dict)
    assert result["provides"] == ["grove_actions"]
    coordinator.mount.assert_called_once()
    call_args = coordinator.mount.call_args
    assert call_args[0][0] == "tools"
    assert call_args[1]["name"] == "grove_actions"


@pytest.mark.asyncio
async def test_tool_has_required_properties(coordinator, monkeypatch):
    """Registered tool has name, description, input_schema, execute."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    await mount(coordinator)
    tool = coordinator.mount.call_args[0][1]
    assert isinstance(tool.name, str) and tool.name == "grove_actions"
    assert isinstance(tool.description, str) and len(tool.description) > 0
    assert isinstance(tool.input_schema, dict)
    assert "properties" in tool.input_schema
    assert callable(tool.execute)


@pytest.mark.asyncio
async def test_execute_open_file_posts_action_event(coordinator, monkeypatch):
    """execute() POSTs correct payload for open_file action."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    monkeypatch.setenv("AMPLIFIER_GROVE_PROJECT_ID", "project-xyz")
    await mount(coordinator)
    tool = coordinator.mount.call_args[0][1]

    mock_response = MagicMock()
    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(return_value=mock_response)
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client_instance):
        result = await tool.execute(
            {"action": "open_file", "data": {"path": "src/index.ts"}}
        )

    assert result.success is True
    assert "open_file" in result.output
    mock_client_instance.post.assert_called_once()
    payload = mock_client_instance.post.call_args[1]["json"]
    assert payload["type"] == "action"
    assert payload["event"] == "open_file"
    assert payload["data"] == {"path": "src/index.ts"}
    assert payload["host_context"]["project_id"] == "project-xyz"


@pytest.mark.asyncio
async def test_execute_returns_failure_on_http_error(coordinator, monkeypatch):
    """execute() returns ToolResult(success=False) on HTTP errors."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    await mount(coordinator)
    tool = coordinator.mount.call_args[0][1]

    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(
        side_effect=Exception("connection refused")
    )
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client_instance):
        result = await tool.execute({"action": "open_file", "data": {"path": "x"}})

    assert result.success is False
    assert "failed" in result.output
