"""
Minimal client for the Gemini API (free tier), using plain HTTPS requests,
so no extra package is needed.

Requires in .streamlit/secrets.toml:

    [gemini]
    api_key = "your-google-ai-studio-key"
    model = "gemini-flash-latest"      # optional

The model name is configurable because Google retires old model names.
If you get a "model not found" error, open Google AI Studio, pick a
current Flash model that is available on the free tier, and put its
name in secrets.toml.

Everything here fails soft: callers catch AIUnavailableError and carry
on without AI, so the leave workflow never depends on the AI service.
"""

import json
import re

import requests
import streamlit as st

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-flash-latest"
REQUEST_TIMEOUT_SECONDS = 30
DEFAULT_MAX_OUTPUT_TOKENS = 2048  # thinking models spend part of this on reasoning


class AIUnavailableError(Exception):
    """Raised when the AI service cannot be used right now."""


def _load_config():
    """Returns (api_key, model) or None when not configured."""
    try:
        config = st.secrets["gemini"]
        return config["api_key"], config.get("model", DEFAULT_MODEL)
    except Exception:
        return None


def ai_is_configured():
    return _load_config() is not None


def _extract_json_object(text):
    """
    Finds and parses the JSON object inside the model output. Tolerates code
    fences and extra words before or after the object.
    """
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    candidates = [cleaned]
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start:end + 1])

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None


def _build_payload(system_instruction, user_text, max_output_tokens, disable_thinking):
    generation_config = {
        "temperature": 0.2,
        "maxOutputTokens": max_output_tokens,
        "responseMimeType": "application/json",
    }
    if disable_thinking:
        # This is a short formatting task, so extra reasoning is not needed.
        generation_config["thinkingConfig"] = {"thinkingBudget": 0}

    return {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": generation_config,
    }


def _post(model, api_key, payload):
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    try:
        return requests.post(
            f"{GEMINI_BASE_URL}/{model}:generateContent",
            json=payload,
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout as e:
        print(f"[ai_client] Timeout: {e!r}")
        raise AIUnavailableError("The AI service took too long to answer. Please try again.")
    except requests.exceptions.SSLError as e:
        print(f"[ai_client] SSL error: {e!r}")
        raise AIUnavailableError(
            "A secure connection to the AI service could not be made (SSL). "
            "An antivirus, VPN or proxy may be blocking it."
        )
    except requests.RequestException as e:
        print(f"[ai_client] Connection error: {e!r}")
        raise AIUnavailableError(
            "Could not reach the AI service from this computer. "
            "Run test_gemini.py to find out why."
        )


def ask_ai_json(system_instruction, user_text, max_output_tokens=DEFAULT_MAX_OUTPUT_TOKENS):
    """
    Sends one request and returns the answer parsed as a JSON object (dict).
    Raises AIUnavailableError on any problem.
    """
    config = _load_config()
    if config is None:
        raise AIUnavailableError("AI is not configured. Add a [gemini] api_key to secrets.toml.")

    api_key, model = config
    max_output_tokens = max(max_output_tokens, DEFAULT_MAX_OUTPUT_TOKENS)

    response = _post(
        model, api_key,
        _build_payload(system_instruction, user_text, max_output_tokens, disable_thinking=True),
    )

    # Some models do not allow switching thinking off. Retry once without it.
    if response.status_code == 400:
        response = _post(
            model, api_key,
            _build_payload(system_instruction, user_text, max_output_tokens, disable_thinking=False),
        )

    if response.status_code == 429:
        raise AIUnavailableError("The free AI quota is used up for now. Please try again later.")
    if response.status_code == 404:
        raise AIUnavailableError(
            f"AI model '{model}' was not found. Set a current model name under [gemini] in secrets.toml."
        )
    if response.status_code in (400, 401, 403):
        raise AIUnavailableError("The AI service rejected the request. Check the API key in secrets.toml.")
    if response.status_code != 200:
        raise AIUnavailableError(f"The AI service returned an error ({response.status_code}).")

    try:
        candidate = response.json()["candidates"][0]
    except Exception:
        raise AIUnavailableError("The AI returned an empty or blocked response.")

    finish_reason = candidate.get("finishReason", "")
    parts = (candidate.get("content") or {}).get("parts") or []
    # Skip the model's internal reasoning parts, keep only the answer text.
    text = "".join(
        part.get("text", "") for part in parts if isinstance(part, dict) and not part.get("thought")
    )

    data = _extract_json_object(text)
    if data is not None:
        return data

    # Help with debugging: this goes to the terminal running Streamlit, not to the student.
    print(f"[ai_client] Unreadable AI answer (finishReason={finish_reason}): {text[:300]!r}")

    if finish_reason == "MAX_TOKENS":
        raise AIUnavailableError("The AI answer was cut off. Please try again.")
    raise AIUnavailableError("The AI returned an answer in an unexpected format.")
