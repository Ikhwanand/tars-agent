"""
TARS Agent — Vision Tools

Provides dual vision capabilities:
  - Screenshot capture: captures the current screen using mss
  - Webcam capture: captures a frame from the default webcam using OpenCV

Images are analyzed by a NVIDIA NIM vision model (Llama 3.2 Vision)
via the OpenAI-compatible endpoint. Results are returned as text
descriptions that the main LLM can use to take action.

All capture tools are SAFE (auto-approved). Analysis uses the captured
image + a user question to produce a description.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
import tempfile
from pathlib import Path

from livekit.agents import RunContext, function_tool
from livekit.agents.llm import ToolError

logger = logging.getLogger("tars.tools.vision")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _capture_screenshot_sync() -> bytes:
    """Capture the primary monitor and return PNG bytes (sync)."""
    import mss

    with mss.mss() as sct:
        monitor = sct.monitors[1]  # Primary monitor
        screenshot = sct.grab(monitor)
        png_bytes = mss.tools.to_png(screenshot.rgb, screenshot.size)
        return png_bytes


def _capture_webcam_sync(camera_index: int = 0) -> bytes:
    """Capture a single frame from the webcam and return JPEG bytes (sync)."""
    import cv2

    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open webcam (index {camera_index})")

    try:
        ret, frame = cap.read()
        if not ret:
            raise RuntimeError("Failed to capture frame from webcam")

        # Encode as JPEG for smaller size
        success, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not success:
            raise RuntimeError("Failed to encode webcam frame")
        return buffer.tobytes()
    finally:
        cap.release()


def _resize_image_if_needed(image_bytes: bytes, max_dimension: int = 1024) -> bytes:
    """Resize image if larger than max_dimension to keep context small."""
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes))
    width, height = img.size

    if width <= max_dimension and height <= max_dimension:
        return image_bytes

    # Maintain aspect ratio
    ratio = min(max_dimension / width, max_dimension / height)
    new_size = (int(width * ratio), int(height * ratio))
    img = img.resize(new_size, Image.LANCZOS)

    output = io.BytesIO()
    fmt = "JPEG" if not image_bytes[:4] == b"\x89PNG" else "PNG"
    img.save(output, format=fmt, quality=85)
    return output.getvalue()


async def _analyze_image_with_vision_model(
    image_bytes: bytes,
    question: str,
    image_format: str = "jpeg",
) -> str:
    """Send image + question to NVIDIA NIM vision model for analysis.

    Uses the OpenAI-compatible chat completions endpoint with
    meta/llama-3.2-90b-vision-instruct.
    """
    import aiohttp

    api_key = os.getenv("NVIDIA_API_KEY", "")
    model = os.getenv("NVIDIA_VISION_MODEL", "meta/llama-3.2-90b-vision-instruct")
    base_url = "https://integrate.api.nvidia.com/v1"

    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY not set — cannot analyze image.")

    # Encode image as base64 data URL
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    data_url = f"data:image/{image_format};base64,{b64}"

    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": question,
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": data_url},
                    },
                ],
            }
        ],
        "max_tokens": 1024,
        "temperature": 0.2,
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"{base_url}/chat/completions",
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=aiohttp.ClientTimeout(total=60),
        ) as response:
            if response.status != 200:
                body = await response.text()
                raise RuntimeError(
                    f"Vision API returned {response.status}: {body[:500]}"
                )
            data = await response.json()
            return data["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# Vision Mixin
# ---------------------------------------------------------------------------

class VisionMixin:
    """Mixin providing vision tools for a TARS Agent.

    Tools:
        - take_screenshot: Capture the current screen (SAFE)
        - capture_webcam: Capture a webcam frame (SAFE)
        - analyze_screen: Screenshot + analyze with vision model (SAFE)
        - analyze_webcam: Webcam capture + analyze with vision model (SAFE)
    """

    @function_tool()
    async def take_screenshot(
        self,
        context: RunContext,
    ) -> dict:
        """Take a screenshot of the user's screen and save it.
        Returns the file path and basic image info.
        """
        try:
            png_bytes = await asyncio.to_thread(_capture_screenshot_sync)

            # Save to temp directory
            temp_dir = Path(tempfile.gettempdir()) / "tars_vision"
            temp_dir.mkdir(exist_ok=True)
            filepath = temp_dir / "screenshot.png"
            filepath.write_bytes(png_bytes)

            return {
                "status": "captured",
                "path": str(filepath),
                "size_bytes": len(png_bytes),
                "format": "png",
            }
        except ImportError:
            raise ToolError(
                "mss is not installed. Cannot capture screenshots. "
                "Install with: pip install mss"
            )
        except Exception as e:
            raise ToolError(f"Error capturing screenshot: {e}") from e

    @function_tool()
    async def capture_webcam(
        self,
        context: RunContext,
        camera_index: int = 0,
    ) -> dict:
        """Capture a photo from the user's webcam.

        Args:
            camera_index: Which camera to use (0 = default webcam).
        """
        try:
            jpeg_bytes = await asyncio.to_thread(
                _capture_webcam_sync, camera_index
            )

            # Save to temp directory
            temp_dir = Path(tempfile.gettempdir()) / "tars_vision"
            temp_dir.mkdir(exist_ok=True)
            filepath = temp_dir / "webcam.jpg"
            filepath.write_bytes(jpeg_bytes)

            return {
                "status": "captured",
                "path": str(filepath),
                "size_bytes": len(jpeg_bytes),
                "format": "jpeg",
            }
        except ImportError:
            raise ToolError(
                "opencv-python is not installed. Cannot capture webcam. "
                "Install with: pip install opencv-python"
            )
        except RuntimeError as e:
            raise ToolError(f"Webcam error: {e}") from e
        except Exception as e:
            raise ToolError(f"Error capturing webcam: {e}") from e

    @function_tool()
    async def analyze_screen(
        self,
        context: RunContext,
        question: str = "Describe what you see on the screen in detail.",
    ) -> dict:
        """Take a screenshot and analyze it with the vision model.
        Use this when you need to understand what's on the user's screen.

        Args:
            question: What to ask about the screenshot. Be specific for better results.
        """
        try:
            # Capture
            png_bytes = await asyncio.to_thread(_capture_screenshot_sync)

            # Resize to keep tokens manageable
            resized = await asyncio.to_thread(
                _resize_image_if_needed, png_bytes, 1024
            )

            # Analyze
            analysis = await _analyze_image_with_vision_model(
                resized, question, image_format="png"
            )

            # Save screenshot for reference
            temp_dir = Path(tempfile.gettempdir()) / "tars_vision"
            temp_dir.mkdir(exist_ok=True)
            filepath = temp_dir / "screenshot_analyzed.png"
            filepath.write_bytes(png_bytes)

            return {
                "analysis": analysis,
                "screenshot_path": str(filepath),
                "question": question,
            }
        except ImportError as e:
            raise ToolError(f"Missing dependency: {e}") from e
        except RuntimeError as e:
            raise ToolError(f"Vision analysis failed: {e}") from e
        except Exception as e:
            raise ToolError(f"Error analyzing screen: {e}") from e

    @function_tool()
    async def analyze_webcam(
        self,
        context: RunContext,
        question: str = "Describe what you see in this webcam image.",
        camera_index: int = 0,
    ) -> dict:
        """Capture a webcam photo and analyze it with the vision model.
        Use this to see and understand the user's environment.

        Args:
            question: What to ask about the image. Be specific for better results.
            camera_index: Which camera to use (0 = default webcam).
        """
        try:
            # Capture
            jpeg_bytes = await asyncio.to_thread(
                _capture_webcam_sync, camera_index
            )

            # Resize
            resized = await asyncio.to_thread(
                _resize_image_if_needed, jpeg_bytes, 1024
            )

            # Analyze
            analysis = await _analyze_image_with_vision_model(
                resized, question, image_format="jpeg"
            )

            # Save for reference
            temp_dir = Path(tempfile.gettempdir()) / "tars_vision"
            temp_dir.mkdir(exist_ok=True)
            filepath = temp_dir / "webcam_analyzed.jpg"
            filepath.write_bytes(jpeg_bytes)

            return {
                "analysis": analysis,
                "webcam_path": str(filepath),
                "question": question,
            }
        except ImportError as e:
            raise ToolError(f"Missing dependency: {e}") from e
        except RuntimeError as e:
            raise ToolError(f"Vision analysis failed: {e}") from e
        except Exception as e:
            raise ToolError(f"Error analyzing webcam: {e}") from e
