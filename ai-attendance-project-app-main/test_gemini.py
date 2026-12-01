"""
Stand-alone check for the Gemini connection. Run it from the project folder:

    python test_gemini.py

It reads the key from .streamlit/secrets.toml (the key is never printed).

Step 1 asks Google for the list of models available to your key. That is a
quick request that needs no text generation, so it separates "network
problem" from "this model is slow or stuck".
Step 2 then tries a few models, one by one, and prints how long each took.
"""

import re
import socket
import sys
import time

import requests

SECRETS_PATH = ".streamlit/secrets.toml"
HOST = "generativelanguage.googleapis.com"
BASE = f"https://{HOST}/v1beta"
# Tried in this order, but only if Google lists them for your key.
PREFERRED_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-lite-latest",
]


def read_gemini_settings():
    try:
        text = open(SECRETS_PATH, encoding="utf-8").read()
    except OSError:
        sys.exit(f"Could not open {SECRETS_PATH}. Run this from the project folder.")

    section = re.search(r"\[gemini\](.*?)(?:\n\[|\Z)", text, re.S)
    if not section:
        sys.exit("No [gemini] section found in secrets.toml.")

    def value(name, default=None):
        match = re.search(rf'^\s*{name}\s*=\s*"([^"]*)"', section.group(1), re.M)
        return match.group(1) if match else default

    key = value("api_key")
    if not key:
        sys.exit("No api_key found under [gemini] in secrets.toml.")
    return key, value("model", "gemini-flash-latest")


def list_models(key):
    """Step 1: quick request without generation. Returns True if it worked."""
    print("\nStep 1: asking Google which models your key can use (quick request)")
    started = time.time()
    try:
        response = requests.get(
            f"{BASE}/models?pageSize=200", headers={"x-goog-api-key": key}, timeout=20
        )
    except requests.RequestException as e:
        print(f"   FAILED after {time.time() - started:.1f}s: {e!r}")
        print("   Even this quick request fails, so the problem is your network (firewall, VPN,")
        print("   antivirus or proxy). Try a mobile hotspot.")
        return None

    print(f"   HTTP {response.status_code} in {time.time() - started:.1f}s")
    if response.status_code != 200:
        print("   Response:", response.text[:300])
        return None

    names = []
    for item in response.json().get("models", []):
        if "generateContent" in item.get("supportedGenerationMethods", []):
            name = item["name"].replace("models/", "")
            if "flash" in name and "image" not in name and "tts" not in name:
                names.append(name)
    print("   Network is fine. Flash models available to your key:")
    for name in names[:15]:
        print("     -", name)
    return names


def _generate(key, model, with_thinking_off):
    generation_config = {"maxOutputTokens": 300}
    if with_thinking_off:
        generation_config["thinkingConfig"] = {"thinkingBudget": 0}
    body = {
        "contents": [{"parts": [{"text": 'Reply with exactly this JSON: {"ok": true}'}]}],
        "generationConfig": generation_config,
    }
    return requests.post(
        f"{BASE}/models/{model}:generateContent",
        json=body,
        headers={"x-goog-api-key": key},
        timeout=25,
    )


def try_model(key, model):
    """Step 2: one short generation. Returns True if it answered."""
    print(f"\n   Trying model: {model}")
    started = time.time()
    try:
        response = _generate(key, model, with_thinking_off=True)
        if response.status_code == 400:  # some models do not allow switching thinking off
            response = _generate(key, model, with_thinking_off=False)
    except requests.exceptions.Timeout:
        print(f"      TIMEOUT after {time.time() - started:.0f}s")
        return False
    except requests.RequestException as e:
        print(f"      ERROR after {time.time() - started:.1f}s: {e!r}")
        return False

    elapsed = time.time() - started
    if response.status_code == 200:
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            answer = "".join(p.get("text", "") for p in parts).strip()
        except Exception:
            answer = response.text[:150]
        print(f"      WORKS in {elapsed:.1f}s. Answer: {answer[:100]}")
        return True

    print(f"      HTTP {response.status_code} in {elapsed:.1f}s: {response.text[:200]}")
    return False


def main():
    key, configured_model = read_gemini_settings()
    print(f"Model in secrets.toml: {configured_model}")
    print(f"Key found: yes (length {len(key)}, not shown)")

    try:
        socket.getaddrinfo(HOST, 443)
    except OSError as e:
        sys.exit(f"\nDNS lookup failed: {e!r}\nYour computer cannot find Google's server.")

    available = list_models(key)
    if available is None:
        return

    print("\nStep 2: trying models one by one")
    candidates = [m for m in PREFERRED_MODELS if m in available]
    if not candidates:
        candidates = [m for m in available if "latest" not in m and "2.5" not in m][:3]

    working = []
    for model in candidates:
        if try_model(key, model):
            working.append(model)
        if len(working) == 2:
            break

    print("\n----- Result -----")
    if working:
        print(f"Models that work from this computer: {', '.join(working)}")
        print(f'Put this in .streamlit/secrets.toml under [gemini]:  model = "{working[0]}"')
        print("Then restart Streamlit and try the AI button again.")
    else:
        print("The network is fine, but no model answered. Wait a few minutes (free-tier load)")
        print("or send me this output.")


main()
