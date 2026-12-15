"""Calls the Gemini API with a plain web request (no extra library needed)."""
import requests

from app.config import GEMINI_API_KEY, GEMINI_MODEL


class LlmError(Exception):
    """A problem with the AI service, written so a nurse or developer can understand it."""


def is_configured() -> bool:
    return bool(GEMINI_API_KEY and GEMINI_MODEL)


def generate(prompt: str) -> str:
    if not is_configured():
        raise LlmError("The AI service is not set up yet. Set GEMINI_API_KEY and GEMINI_MODEL, then restart the server.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    try:
        response = requests.post(
            url,
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1},   # low = sticks to the excerpts
            },
            timeout=45,
        )
    except requests.RequestException:
        raise LlmError("Could not reach the AI service. Check the internet connection.")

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
