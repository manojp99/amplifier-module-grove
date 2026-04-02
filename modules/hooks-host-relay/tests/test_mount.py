"""Tests for hooks-host-relay module."""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# We need to mock amplifier_core before importing mount
import sys
from types import ModuleType

# Create mock amplifier_core.models
mock_models = ModuleType("amplifier_core.models")


class MockHookResult:
    def __init__(self, action="continue"):
        self.action = action


mock_models.HookResult = MockHookResult

mock_amplifier_core = ModuleType("amplifier_core")
mock_amplifier_core.models = mock_models

sys.modules["amplifier_core"] = mock_amplifier_core
sys.modules["amplifier_core.models"] = mock_models

from amplifier_module_hooks_host_relay import mount


@pytest.fixture
def coordinator():
    c = MagicMock()
    c.hooks = MagicMock()
    unregister_fn = MagicMock()
    c.hooks.register = MagicMock(return_value=unregister_fn)
    c.session_id = "test-session-123"
    return c


@pytest.mark.asyncio
async def test_mount_returns_noop_callable_when_grove_url_absent(
    coordinator, monkeypatch
):
    """When AMPLIFIER_GROVE_URL is not set, mount() returns a callable (not None)."""
    monkeypatch.delenv("AMPLIFIER_GROVE_URL", raising=False)
    result = await mount(coordinator)
    assert callable(result)
    coordinator.hooks.register.assert_not_called()


@pytest.mark.asyncio
async def test_mount_registers_wildcard_handler_when_grove_url_present(
    coordinator, monkeypatch
):
    """When AMPLIFIER_GROVE_URL is set, mount() registers a wildcard handler."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    result = await mount(coordinator)
    assert callable(result)
    coordinator.hooks.register.assert_called_once()
    call_args = coordinator.hooks.register.call_args
    assert call_args[0][0] == "*"  # wildcard event
    assert call_args[1]["priority"] == 99
    assert call_args[1]["name"] == "grove_host_relay"


@pytest.mark.asyncio
async def test_handler_skips_sub_sessions(coordinator, monkeypatch):
    """Handler skips events with parent_id (sub-sessions)."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    await mount(coordinator)
    handler = coordinator.hooks.register.call_args[0][1]

    with patch("httpx.AsyncClient") as mock_client:
        result = await handler("tool:post", {"parent_id": "parent-123"})
        assert result.action == "continue"
        mock_client.assert_not_called()


@pytest.mark.asyncio
async def test_handler_skips_events_not_in_relay_events(coordinator, monkeypatch):
    """Handler skips events not in the relay_events allowlist."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    await mount(coordinator, config={"relay_events": ["tool:post"]})
    handler = coordinator.hooks.register.call_args[0][1]

    with patch("httpx.AsyncClient") as mock_client:
        result = await handler("some:other:event", {})
        assert result.action == "continue"
        mock_client.assert_not_called()


@pytest.mark.asyncio
async def test_handler_posts_lifecycle_event_to_grove(coordinator, monkeypatch):
    """Handler POSTs correct payload for qualifying events."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    monkeypatch.setenv("AMPLIFIER_GROVE_PROJECT_ID", "project-abc")
    await mount(coordinator)
    handler = coordinator.hooks.register.call_args[0][1]

    mock_response = MagicMock()
    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(return_value=mock_response)
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client_instance):
        result = await handler("tool:post", {"tool_name": "bash"})

    assert result.action == "continue"
    mock_client_instance.post.assert_called_once()
    call_args = mock_client_instance.post.call_args
    assert call_args[0][0] == "http://localhost:3001/api/amplifier/events"
    payload = call_args[1]["json"]
    assert payload["type"] == "lifecycle"
    assert payload["event"] == "tool:post"
    assert payload["host_context"]["project_id"] == "project-abc"
    assert payload["amplifier_session_id"] == "test-session-123"


@pytest.mark.asyncio
async def test_handler_swallows_http_errors(coordinator, monkeypatch):
    """Handler swallows HTTP errors and returns continue."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    await mount(coordinator)
    handler = coordinator.hooks.register.call_args[0][1]

    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(side_effect=Exception("connection refused"))
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)

    with patch("httpx.AsyncClient", return_value=mock_client_instance):
        result = await handler("tool:post", {})

    assert result.action == "continue"


@pytest.mark.asyncio
async def test_cleanup_calls_unregister(coordinator, monkeypatch):
    """The cleanup callable calls the unregister function."""
    monkeypatch.setenv("AMPLIFIER_GROVE_URL", "http://localhost:3001")
    cleanup = await mount(coordinator)
    unregister_fn = coordinator.hooks.register.return_value
    cleanup()
    unregister_fn.assert_called_once()
