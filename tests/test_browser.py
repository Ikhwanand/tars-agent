"""
TARS Agent — Browser Automation Tests

Tests for:
- Browser action registry
- BrowserMixin methods (with mocked Playwright)
- Helper functions
- Error handling for missing browser
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from tars.tools.browser import (
    BROWSER_ACTIONS,
    BrowserMixin,
    navigate_to,
    get_page_text,
    get_page_title,
    click_element,
    fill_input,
    execute_javascript,
)


# ---------------------------------------------------------------------------
# Helper to run async
# ---------------------------------------------------------------------------

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Action Registry
# ---------------------------------------------------------------------------

class TestBrowserActions:
    """Test the action permissions registry."""

    def test_navigate_is_moderate(self):
        assert BROWSER_ACTIONS["navigate_to"] == "MODERATE"

    def test_get_text_is_safe(self):
        assert BROWSER_ACTIONS["get_page_text"] == "SAFE"

    def test_click_is_moderate(self):
        assert BROWSER_ACTIONS["click_element"] == "MODERATE"

    def test_fill_is_moderate(self):
        assert BROWSER_ACTIONS["fill_input"] == "MODERATE"

    def test_screenshot_is_safe(self):
        assert BROWSER_ACTIONS["take_page_screenshot"] == "SAFE"

    def test_js_is_moderate(self):
        assert BROWSER_ACTIONS["execute_javascript"] == "MODERATE"

    def test_close_is_safe(self):
        assert BROWSER_ACTIONS["close_browser"] == "SAFE"


# ---------------------------------------------------------------------------
# Mock Page Factory
# ---------------------------------------------------------------------------

def _make_mock_page(title="Test Page", url="https://example.com", text="Hello World"):
    """Create a mock Playwright page."""
    page = AsyncMock()
    page.title = AsyncMock(return_value=title)
    page.url = url
    page.inner_text = AsyncMock(return_value=text)
    page.click = AsyncMock()
    page.fill = AsyncMock()
    page.evaluate = AsyncMock(return_value="result")
    page.screenshot = AsyncMock()
    page.wait_for_load_state = AsyncMock()

    response = MagicMock()
    response.status = 200
    page.goto = AsyncMock(return_value=response)

    return page


# ---------------------------------------------------------------------------
# Helper Function Tests
# ---------------------------------------------------------------------------

class TestNavigateTo:
    """Test navigate_to helper."""

    def test_returns_page_info(self):
        page = _make_mock_page()
        result = _run(navigate_to(page, "https://example.com"))
        assert result["title"] == "Test Page"
        assert result["url"] == "https://example.com"
        assert result["status"] == 200

    def test_calls_goto(self):
        page = _make_mock_page()
        _run(navigate_to(page, "https://test.com"))
        page.goto.assert_called_once()


class TestGetPageText:
    """Test get_page_text helper."""

    def test_returns_text(self):
        page = _make_mock_page(text="Page content here")
        result = _run(get_page_text(page))
        assert "Page content here" in result

    def test_truncates_long_text(self):
        long_text = "x" * 10000
        page = _make_mock_page(text=long_text)
        result = _run(get_page_text(page, max_length=100))
        assert len(result) < 10000
        assert "truncated" in result


class TestGetPageTitle:
    """Test get_page_title helper."""

    def test_returns_title(self):
        page = _make_mock_page(title="My Page")
        result = _run(get_page_title(page))
        assert result == "My Page"


class TestClickElement:
    """Test click_element helper."""

    def test_click_calls_page(self):
        page = _make_mock_page()
        _run(click_element(page, "#button"))
        page.click.assert_called_once()

    def test_returns_result_dict(self):
        page = _make_mock_page()
        result = _run(click_element(page, ".link"))
        assert result["status"] == "clicked"
        assert "new_url" in result


class TestFillInput:
    """Test fill_input helper."""

    def test_fill_calls_page(self):
        page = _make_mock_page()
        _run(fill_input(page, "#name", "TARS"))
        page.fill.assert_called_once()

    def test_returns_result_dict(self):
        page = _make_mock_page()
        result = _run(fill_input(page, "#email", "tars@example.com"))
        assert result["value"] == "tars@example.com"
        assert result["status"] == "filled"


class TestExecuteJavascript:
    """Test execute_javascript helper."""

    def test_evaluates_script(self):
        page = _make_mock_page()
        result = _run(execute_javascript(page, "document.title"))
        assert result == "result"


# ---------------------------------------------------------------------------
# BrowserMixin Tests
# ---------------------------------------------------------------------------

class TestBrowserMixin:
    """Test the BrowserMixin methods."""

    def test_no_browser_get_text(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_get_text())
        assert "No browser open" in result

    def test_no_browser_click(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_click("#btn"))
        assert "No browser open" in result

    def test_no_browser_fill(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_fill("#input", "text"))
        assert "No browser open" in result

    def test_no_browser_screenshot(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_screenshot())
        assert "No browser open" in result

    def test_no_browser_run_js(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_run_js("1+1"))
        assert "No browser open" in result

    def test_browse_close_without_browser(self):
        mixin = BrowserMixin()
        result = _run(mixin.browse_close())
        assert "closed" in result.lower()

    def test_browse_get_text_with_page(self):
        mixin = BrowserMixin()
        mixin._page_instance = _make_mock_page(text="Browser content")
        result = _run(mixin.browse_get_text())
        assert "Browser content" in result

    def test_browse_click_success(self):
        mixin = BrowserMixin()
        mixin._page_instance = _make_mock_page()
        result = _run(mixin.browse_click("#button"))
        assert "Clicked" in result

    def test_browse_fill_success(self):
        mixin = BrowserMixin()
        mixin._page_instance = _make_mock_page()
        result = _run(mixin.browse_fill("#name", "TARS"))
        assert "Filled" in result
        assert "TARS" in result

    def test_browse_run_js_success(self):
        mixin = BrowserMixin()
        mixin._page_instance = _make_mock_page()
        result = _run(mixin.browse_run_js("document.title"))
        assert "result" in result

    def test_browse_click_error_handled(self):
        mixin = BrowserMixin()
        page = _make_mock_page()
        page.click = AsyncMock(side_effect=Exception("Element not found"))
        mixin._page_instance = page
        result = _run(mixin.browse_click("#missing"))
        assert "failed" in result.lower()

    def test_browse_fill_error_handled(self):
        mixin = BrowserMixin()
        page = _make_mock_page()
        page.fill = AsyncMock(side_effect=Exception("Not an input"))
        mixin._page_instance = page
        result = _run(mixin.browse_fill("#div", "text"))
        assert "failed" in result.lower()

    def test_browse_close_with_browser(self):
        mixin = BrowserMixin()
        mixin._browser_instance = AsyncMock()
        mixin._pw_instance = AsyncMock()
        mixin._page_instance = _make_mock_page()
        result = _run(mixin.browse_close())
        assert "closed" in result.lower()
        assert mixin._browser_instance is None
        assert mixin._pw_instance is None


# ---------------------------------------------------------------------------
# Context-Aware Vision (personality prompt)
# ---------------------------------------------------------------------------

class TestContextAwareVision:
    """Test that the system prompt includes vision instructions."""

    def test_prompt_contains_vision_section(self):
        from tars.personality import build_system_prompt
        prompt = build_system_prompt(humor_level=50)
        assert "Context-Aware Vision" in prompt

    def test_prompt_contains_proactive_keywords(self):
        from tars.personality import build_system_prompt
        prompt = build_system_prompt()
        assert "PROACTIVELY" in prompt

    def test_prompt_contains_vision_triggers(self):
        from tars.personality import build_system_prompt
        prompt = build_system_prompt()
        assert "look at my screen" in prompt
        assert "webcam" in prompt

    def test_prompt_contains_no_spam_guard(self):
        from tars.personality import build_system_prompt
        prompt = build_system_prompt()
        assert "without reason" in prompt
