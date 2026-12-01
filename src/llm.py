"""Optional language-model helper. The rest of the system still runs without it."""

from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

# Try these names in order if a model is not available on the account.
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-flash-latest",
]


def _redact(message: str) -> str:
    """Remove anything that looks like a secret from an error string."""
    text = str(message)
    text = re.sub(r"AIza[0-9A-Za-z_-]+", "[redacted]", text)
    text = re.sub(r"(?i)(api[_-]?key|token|bearer)\s*[=:]\s*\S+", r"\1=[redacted]", text)
    return text


def short_error(message: str) -> str:
    """Keep a short, safe error string for logs and playlist notes."""
    text = _redact(message)
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "429 RESOURCE_EXHAUSTED (rate or quota limit reached)"
    first = text.splitlines()[0].strip()
    return first[:180]


class LanguageModel:
    """A thin wrapper that never raises out to the playlist pipeline."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.available = False
        self.model_name: Optional[str] = None
        self.error: Optional[str] = None
        self._client = None
        self._remaining_models: List[str] = list(MODEL_CANDIDATES)
        if enabled:
            self._setup()
        else:
            self.error = "Language model use was turned off."

    def _setup(self) -> None:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            self.error = "GEMINI_API_KEY is not set, so the rule-based fallback is used."
            return
        try:
            from google import genai

            self._client = genai.Client(api_key=key)
            self.available = True
        except Exception as exc:  # pragma: no cover - depends on the install
            self.error = short_error(f"Could not start the language model client ({type(exc).__name__}: {exc}).")
            self._client = None
            self.available = False

    def generate(self, prompt: str) -> Tuple[bool, str]:
        """Return (True, text) on success, or (False, error) on failure."""
        if not self.enabled:
            return False, self.error or "Language model use was turned off."
        if not self.available or self._client is None:
            return False, self.error or "The language model is not available."

        last_error = self.error or "The language model request failed."
        models = list(self._remaining_models)
        if self.model_name and self.model_name in models:
            models.remove(self.model_name)
            models.insert(0, self.model_name)

        for name in models:
            try:
                response = self._client.models.generate_content(model=name, contents=prompt)
                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    last_error = f"The {name} model returned an empty reply."
                    continue
                self.model_name = name
                self.error = None
                return True, text
            except Exception as exc:
                last_error = _redact(f"{type(exc).__name__}: {exc}")
                lowered = last_error.lower()
                # If this model name is gone, try the next one.
                if "not found" in lowered or "not_found" in lowered or "not supported" in lowered:
                    if name in self._remaining_models:
                        self._remaining_models.remove(name)
                    continue
                break

        self.error = last_error
        return False, short_error(last_error)
