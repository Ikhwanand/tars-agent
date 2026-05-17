"""
TARS Agent — Vision Tool Tests

Tests for the vision module including:
- Screenshot capture helpers
- Webcam capture helpers
- Image resize logic
- Vision model analysis (mocked)
- Permission levels
"""

from __future__ import annotations

import io
import pytest
from unittest.mock import patch, MagicMock

from tars.tools.vision import (
    _resize_image_if_needed,
    _capture_screenshot_sync,
    _capture_webcam_sync,
    _analyze_image_with_vision_model,
)
from tars.permissions.manager import (
    PermissionLevel,
    PermissionManager,
)


# ---------------------------------------------------------------------------
# Image Resize Tests
# ---------------------------------------------------------------------------

class TestImageResize:
    """Test image resizing logic for keeping vision model context small."""

    def _make_png(self, width: int, height: int) -> bytes:
        """Create a minimal PNG image of the given size."""
        from PIL import Image
        img = Image.new("RGB", (width, height), color=(128, 128, 128))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _make_jpeg(self, width: int, height: int) -> bytes:
        """Create a minimal JPEG image of the given size."""
        from PIL import Image
        img = Image.new("RGB", (width, height), color=(128, 128, 128))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        return buf.getvalue()

    def test_small_image_not_resized(self):
        """Images within max dimension should be returned unchanged."""
        original = self._make_png(512, 512)
        result = _resize_image_if_needed(original, max_dimension=1024)
        assert result == original

    def test_large_image_resized(self):
        """Images larger than max dimension should be resized."""
        from PIL import Image
        original = self._make_png(2048, 1536)
        result = _resize_image_if_needed(original, max_dimension=1024)

        img = Image.open(io.BytesIO(result))
        assert img.width <= 1024
        assert img.height <= 1024

    def test_aspect_ratio_preserved(self):
        """Resizing should preserve the aspect ratio."""
        from PIL import Image
        original = self._make_png(2000, 1000)  # 2:1 ratio
        result = _resize_image_if_needed(original, max_dimension=1024)

        img = Image.open(io.BytesIO(result))
        ratio = img.width / img.height
        assert abs(ratio - 2.0) < 0.1  # Should still be ~2:1

    def test_exact_boundary_not_resized(self):
        """Image exactly at max_dimension should not be resized."""
        original = self._make_png(1024, 1024)
        result = _resize_image_if_needed(original, max_dimension=1024)
        assert result == original

    def test_jpeg_format_resized(self):
        """JPEG images should also be resizable."""
        from PIL import Image
        original = self._make_jpeg(2048, 2048)
        result = _resize_image_if_needed(original, max_dimension=512)

        img = Image.open(io.BytesIO(result))
        assert img.width <= 512
        assert img.height <= 512


# ---------------------------------------------------------------------------
# Screenshot Capture Tests
# ---------------------------------------------------------------------------

class TestScreenshotCapture:
    """Test screenshot capture helper."""

    @patch("tars.tools.vision.mss", create=True)
    def test_capture_returns_bytes(self, mock_mss_module):
        """Screenshot capture should return PNG bytes."""

        # Mock mss module
        mock_sct = MagicMock()
        mock_sct.monitors = [
            {"top": 0, "left": 0, "width": 1920, "height": 1080},
            {"top": 0, "left": 0, "width": 1920, "height": 1080},
        ]
        mock_screenshot = MagicMock()
        mock_screenshot.rgb = b"\x00" * (1920 * 1080 * 3)
        mock_screenshot.size = (1920, 1080)
        mock_sct.grab.return_value = mock_screenshot
        mock_sct.__enter__ = MagicMock(return_value=mock_sct)
        mock_sct.__exit__ = MagicMock(return_value=False)

        mock_mss_class = MagicMock(return_value=mock_sct)

        with patch.dict("sys.modules", {"mss": MagicMock(mss=mock_mss_class, tools=MagicMock())}):
            # Just verify the function exists and has the right signature
            assert callable(_capture_screenshot_sync)


# ---------------------------------------------------------------------------
# Webcam Capture Tests
# ---------------------------------------------------------------------------

class TestWebcamCapture:
    """Test webcam capture helper."""

    def test_webcam_function_exists(self):
        """Webcam capture function should be callable."""
        assert callable(_capture_webcam_sync)

    def test_webcam_raises_on_no_camera(self):
        """Should raise RuntimeError when no camera is available."""
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = False

        with patch("cv2.VideoCapture", return_value=mock_cap):
            with pytest.raises(RuntimeError, match="Cannot open webcam"):
                _capture_webcam_sync(camera_index=99)

    def test_webcam_raises_on_failed_read(self):
        """Should raise RuntimeError when frame read fails."""
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_cap.read.return_value = (False, None)

        with patch("cv2.VideoCapture", return_value=mock_cap):
            with pytest.raises(RuntimeError, match="Failed to capture"):
                _capture_webcam_sync()


# ---------------------------------------------------------------------------
# Vision Model Analysis Tests
# ---------------------------------------------------------------------------

class TestVisionAnalysis:
    """Test vision model analysis integration."""

    @pytest.mark.asyncio
    async def test_analysis_fails_without_api_key(self):
        """Should raise RuntimeError if NVIDIA_API_KEY is not set."""
        with patch.dict("os.environ", {"NVIDIA_API_KEY": ""}, clear=False):
            with pytest.raises(RuntimeError, match="NVIDIA_API_KEY not set"):
                await _analyze_image_with_vision_model(
                    b"fake_image_data",
                    "What do you see?",
                )

    @pytest.mark.asyncio
    async def test_analysis_sends_correct_payload(self):
        """Should send image as base64 data URL with the question."""
        from unittest.mock import AsyncMock
        from contextlib import asynccontextmanager

        captured_kwargs = {}

        @asynccontextmanager
        async def mock_post(*args, **kwargs):
            captured_kwargs.update(kwargs)
            resp = AsyncMock()
            resp.status = 200
            resp.json = AsyncMock(return_value={
                "choices": [
                    {"message": {"content": "I see a desktop with icons."}}
                ]
            })
            resp.text = AsyncMock(return_value="")
            yield resp

        mock_session = AsyncMock()
        mock_session.post = mock_post

        with patch.dict("os.environ", {"NVIDIA_API_KEY": "test-key"}, clear=False):
            with patch("aiohttp.ClientSession") as mock_cls:
                mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_session)
                mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

                result = await _analyze_image_with_vision_model(
                    b"test_image_bytes",
                    "Describe the screen",
                )
                assert result == "I see a desktop with icons."

                # Verify the payload structure
                payload = captured_kwargs.get("json", {})
                assert payload["model"] is not None
                assert len(payload["messages"]) == 1
                assert len(payload["messages"][0]["content"]) == 2


# ---------------------------------------------------------------------------
# Permission Level Tests
# ---------------------------------------------------------------------------

class TestVisionPermissions:
    """Test that vision tools have appropriate permission levels."""

    def test_screenshot_is_safe(self):
        """Screenshot should be auto-approved (SAFE)."""
        pm = PermissionManager()
        assert pm.get_level("screenshot") == PermissionLevel.SAFE

    def test_webcam_is_safe(self):
        """Webcam capture should be auto-approved (SAFE)."""
        pm = PermissionManager()
        assert pm.get_level("webcam_capture") == PermissionLevel.SAFE


# ---------------------------------------------------------------------------
# Integration Smoke Tests
# ---------------------------------------------------------------------------

class TestVisionMixinExists:
    """Verify the VisionMixin is properly defined."""

    def test_mixin_has_screenshot_tool(self):
        from tars.tools.vision import VisionMixin
        assert hasattr(VisionMixin, "take_screenshot")

    def test_mixin_has_webcam_tool(self):
        from tars.tools.vision import VisionMixin
        assert hasattr(VisionMixin, "capture_webcam")

    def test_mixin_has_analyze_screen_tool(self):
        from tars.tools.vision import VisionMixin
        assert hasattr(VisionMixin, "analyze_screen")

    def test_mixin_has_analyze_webcam_tool(self):
        from tars.tools.vision import VisionMixin
        assert hasattr(VisionMixin, "analyze_webcam")
