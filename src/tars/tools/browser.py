"""
TARS Agent — Browser Automation Tool

Provides browser control capabilities via Playwright:
  - Navigate to URLs
  - Extract page text/title
  - Click elements and fill forms
  - Take page screenshots
  - Execute JavaScript

All browser actions require MODERATE permission (user approval).
"""

from __future__ import annotations

import logging
import os
import tempfile

logger = logging.getLogger("tars.tools.browser")


# ---------------------------------------------------------------------------
# Browser action registry for permissions
# ---------------------------------------------------------------------------

BROWSER_ACTIONS: dict[str, str] = {
    "navigate_to": "MODERATE",
    "get_page_text": "SAFE",
    "get_page_title": "SAFE",
    "click_element": "MODERATE",
    "fill_input": "MODERATE",
    "take_page_screenshot": "SAFE",
    "execute_javascript": "MODERATE",
    "close_browser": "SAFE",
}


# ---------------------------------------------------------------------------
# Async Browser helpers
# ---------------------------------------------------------------------------

async def _ensure_browser(headless: bool = True):
    """Launch a Playwright browser instance.

    Returns (browser, context, page) tuple.
    Requires Playwright browsers to be installed:
        ``playwright install chromium``
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as e:
        raise RuntimeError(
            "Playwright is not installed. Run: uv add playwright && playwright install chromium"
        ) from e

    pw = await async_playwright().start()
    browser = await pw.chromium.launch(headless=headless)
    context = await browser.new_context(
        viewport={"width": 1280, "height": 720},
        user_agent="TARS-Agent/0.1 (Autonomous Browser)",
    )
    page = await context.new_page()
    return pw, browser, page


async def navigate_to(page, url: str, timeout: int = 30000) -> dict:
    """Navigate to a URL and return page info.

    Args:
        page: Playwright page object.
        url: URL to navigate to.
        timeout: Navigation timeout in ms.

    Returns:
        Dict with title, url, and status.
    """
    response = await page.goto(url, timeout=timeout, wait_until="domcontentloaded")
    status = response.status if response else None
    return {
        "title": await page.title(),
        "url": page.url,
        "status": status,
    }


async def get_page_text(page, max_length: int = 5000) -> str:
    """Extract visible text content from the current page.

    Args:
        page: Playwright page object.
        max_length: Maximum characters to return.

    Returns:
        Extracted text content.
    """
    text = await page.inner_text("body")
    if len(text) > max_length:
        text = text[:max_length] + f"\n\n... (truncated, {len(text)} total chars)"
    return text


async def get_page_title(page) -> str:
    """Get the current page title."""
    return await page.title()


async def click_element(page, selector: str, timeout: int = 5000) -> dict:
    """Click an element on the page.

    Args:
        page: Playwright page object.
        selector: CSS selector for the element.
        timeout: Wait timeout in ms.

    Returns:
        Dict with selector and result status.
    """
    await page.click(selector, timeout=timeout)
    await page.wait_for_load_state("domcontentloaded", timeout=timeout)
    return {
        "selector": selector,
        "status": "clicked",
        "new_url": page.url,
        "new_title": await page.title(),
    }


async def fill_input(
    page, selector: str, value: str, timeout: int = 5000
) -> dict:
    """Fill an input field on the page.

    Args:
        page: Playwright page object.
        selector: CSS selector for the input element.
        value: Text to type.
        timeout: Wait timeout in ms.

    Returns:
        Dict with selector and value filled.
    """
    await page.fill(selector, value, timeout=timeout)
    return {
        "selector": selector,
        "value": value,
        "status": "filled",
    }


async def take_page_screenshot(page) -> str:
    """Take a screenshot of the current page.

    Returns the path to the saved screenshot file.
    """
    output_dir = os.path.join(tempfile.gettempdir(), "tars_browser")
    os.makedirs(output_dir, exist_ok=True)

    import time
    filename = f"page_{int(time.time())}.png"
    filepath = os.path.join(output_dir, filename)

    await page.screenshot(path=filepath, full_page=False)
    logger.info("Screenshot saved: %s", filepath)
    return filepath


async def execute_javascript(page, script: str) -> str:
    """Execute JavaScript on the current page.

    Args:
        page: Playwright page object.
        script: JavaScript code to execute.

    Returns:
        String representation of the result.
    """
    result = await page.evaluate(script)
    return str(result)


# ---------------------------------------------------------------------------
# BrowserMixin for Agent
# ---------------------------------------------------------------------------

class BrowserMixin:
    """Mixin providing browser automation tools for the TARS agent.

    Tools:
        - open_browser: Launch browser and navigate to URL
        - browse_get_text: Extract text from current page
        - browse_click: Click an element
        - browse_fill: Fill an input field
        - browse_screenshot: Take a page screenshot
        - browse_run_js: Execute JavaScript
        - browse_close: Close the browser

    All navigation/interaction tools are MODERATE permission.
    Read-only tools (text, screenshot) are SAFE.
    """

    _pw_instance = None
    _browser_instance = None
    _page_instance = None

    async def open_browser(self, url: str, headless: bool = True) -> str:
        """Launch browser and navigate to a URL.

        Args:
            url: The URL to open.
            headless: Run browser without visible window.

        Returns:
            Page title and URL info.
        """
        try:
            self._pw_instance, self._browser_instance, self._page_instance = (
                await _ensure_browser(headless=headless)
            )
            result = await navigate_to(self._page_instance, url)
            return (
                f"Browser opened: {result['title']} ({result['url']}) "
                f"— Status: {result['status']}"
            )
        except Exception as e:
            return f"Failed to open browser: {e}"

    async def browse_get_text(self, max_length: int = 5000) -> str:
        """Extract visible text from the current page."""
        if not self._page_instance:
            return "No browser open. Call open_browser first."
        return await get_page_text(self._page_instance, max_length)

    async def browse_click(self, selector: str) -> str:
        """Click an element on the page by CSS selector."""
        if not self._page_instance:
            return "No browser open. Call open_browser first."
        try:
            result = await click_element(self._page_instance, selector)
            return (
                f"Clicked '{result['selector']}' — "
                f"Now at: {result['new_title']} ({result['new_url']})"
            )
        except Exception as e:
            return f"Click failed: {e}"

    async def browse_fill(self, selector: str, value: str) -> str:
        """Fill an input field on the page."""
        if not self._page_instance:
            return "No browser open. Call open_browser first."
        try:
            result = await fill_input(self._page_instance, selector, value)
            return f"Filled '{result['selector']}' with: {result['value']}"
        except Exception as e:
            return f"Fill failed: {e}"

    async def browse_screenshot(self) -> str:
        """Take a screenshot of the current page."""
        if not self._page_instance:
            return "No browser open. Call open_browser first."
        filepath = await take_page_screenshot(self._page_instance)
        return f"Screenshot saved: {filepath}"

    async def browse_run_js(self, script: str) -> str:
        """Execute JavaScript on the current page."""
        if not self._page_instance:
            return "No browser open. Call open_browser first."
        try:
            result = await execute_javascript(self._page_instance, script)
            return f"JavaScript result: {result}"
        except Exception as e:
            return f"JS execution failed: {e}"

    async def browse_close(self) -> str:
        """Close the browser."""
        if self._browser_instance:
            await self._browser_instance.close()
            self._browser_instance = None
            self._page_instance = None
        if self._pw_instance:
            await self._pw_instance.stop()
            self._pw_instance = None
        return "Browser closed."
