"""Small Gemini client over the REST API. No extra package is needed (httpx comes with supabase)."""
import os

import httpx
import streamlit as st

DEFAULT_MODEL = "gemini-2.5-flash"


def _config():
    """Reads the key from secrets. Accepted: [gemini] api_key / model, or GEMINI_API_KEY / gemini_api_key at top level."""
    key, model = None, DEFAULT_MODEL
    try:
        section = st.secrets.get("gemini")
        if section:
            key = section.get("api_key") or section.get("key")
            model = section.get("model") or model
        key = key or st.secrets.get("GEMINI_API_KEY") or st.secrets.get("gemini_api_key") or st.secrets.get("GOOGLE_API_KEY")
    except Exception:
        pass
    key = key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    return key, model


def is_configured():
    return bool(_config()[0])


def ask(system_text, history, max_tokens=700):
    """
    history: [{"role": "user" | "assistant", "text": str}], the last item being the new question.
    Returns (ok, text_or_error).
    """
    key, model = _config()
    if not key:
        return False, "The AI key is not set. Add [gemini] api_key to the Streamlit secrets."
    body = {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["text"]}]} for m in history],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens},
    }
    try:
        response = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json=body,
            timeout=30,
        )
    except Exception as exc:
        return False, f"Could not reach the AI service: {exc.__class__.__name__}"
    if response.status_code == 429:
        return False, "The AI is busy right now. Please try again in a minute."
    if response.status_code != 200:
        return False, f"The AI service returned an error ({response.status_code})."
    try:
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
    except Exception:
        return False, "The AI could not answer that. Try asking in a different way."
    return (True, text) if text else (False, "The AI gave an empty answer. Try asking in a different way.")
