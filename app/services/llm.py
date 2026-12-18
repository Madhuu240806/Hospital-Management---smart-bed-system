"""Calls the Gemini API with a plain web request (no extra library needed).

If Google answers "busy" (503) or "too many requests" (429), the call is tried again
a couple of times, then once with the optional fallback model."""
import os
import time

import requests

from app.config import GEMINI_API_KEY, GEMINI_MODEL

# Optional second model, used only if the first stays busy after the retries.
GEMINI_FALLBACK_MODEL = os.environ.get("GEMINI_FALLBACK_MODEL", "").removeprefix("models/")

BUSY_CODES = {429, 500, 502, 503, 504}
WAITS = (1, 3)          # seconds to wait before the 2nd and 3rd try
REQUEST_TIMEOUT = 8     # seconds for one try (the app waits 20 s in total)


class LlmError(Exception):
    """A problem with the AI service, written so a nurse or developer can understand it."""


def is_configured() -> bool:
    return bool(GEMINI_API_KEY and GEMINI_MODEL)


def _one_call(model: str, prompt: str) -> requests.Response:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        return requests.post(
            url,
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1},   # low = sticks to the excerpts
            },
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        raise LlmError("Could not reach the AI service. Check the internet connection.")


def _call_with_retry(model: str, prompt: str) -> requests.Response:
    response = _one_call(model, prompt)
    for wait in WAITS:
        if response.status_code not in BUSY_CODES:
            break
        time.sleep(wait)
        response = _one_call(model, prompt)
    return response


def generate(prompt: str) -> str:
    if not is_configured():
        raise LlmError("The AI service is not set up yet. Set GEMINI_API_KEY and GEMINI_MODEL, then restart the server.")

    response = _call_with_retry(GEMINI_MODEL, prompt)
    if response.status_code in BUSY_CODES and GEMINI_FALLBACK_MODEL and GEMINI_FALLBACK_MODEL != GEMINI_MODEL:
        response = _call_with_retry(GEMINI_FALLBACK_MODEL, prompt)

    if response.status_code != 200:
        try:
            detail = response.json()["error"]["message"]
        except Exception:
            detail = response.text[:200]
        raise LlmError(f"The AI service refused the request ({response.status_code}): {detail}")

    try:
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except (KeyError, IndexError, TypeError, ValueError):
        raise LlmError("The AI service sent an answer in a shape this program did not expect.")
    if not text:
        raise LlmError("The AI service returned an empty answer. Try rephrasing the question.")
    return text
