"""Strict LLM connector.

Rules (v2.0):
  * A failed call raises LLMError. It is never replaced by another kind of answer.
  * The selected model is used exactly, or the call fails. No substitute is picked.
  * Every attempted call is stored in `llm_calls`, with the raw reply, model version and temperature.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar

import httpx

from ..config import runtime_llm_config, settings
from ..database import get_conn, utc_now_iso

T = TypeVar("T")

DEFAULT_TEMPERATURE = 0.2
MAX_ANSWER_TOKENS = 4096  # real answers stay far below this; a model that rambles is stopped
BUSY_WAITS = (5, 20)  # seconds before asking a busy server again; the model and the question stay the same
DEFAULT_TIMEOUT = 300.0  # a full article takes a local 7B model a minute or more

# Problems that will hit every following call too, so a batch should stop calling.
SETUP_ERROR_CODES = {"offline", "model_missing", "no_api_key", "unauthorized"}


class LLMError(Exception):
    """The LLM gave no usable answer. `code` is machine-readable, `message` is for people."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class _Reply:
    content: str = ""
    raw: str = ""
    model_version: str = ""
    num_ctx: Optional[int] = None
    prompt_tokens: Optional[int] = None


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    candidates = [text]
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        candidates.append(fence.group(1))
    brace = re.search(r"(\{.*\})", text, flags=re.DOTALL)
    if brace:
        candidates.append(brace.group(1))
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _with_tag(model: str) -> str:
    """Ollama itself reads 'name' as 'name:latest'; nothing else is treated as equal."""
    return model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"


def _fetch_ollama_models(base_url: str, timeout: float) -> Dict[str, str]:
    """Installed model name -> digest."""
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(f"{base_url}/api/tags")
        resp.raise_for_status()
        return {m["name"]: m.get("digest", "") for m in resp.json().get("models", []) if m.get("name")}


def check_ollama_status() -> Dict[str, Any]:
    base_url = runtime_llm_config.ollama_base_url.rstrip("/")
    selected = runtime_llm_config.ollama_model
    status: Dict[str, Any] = {
        "reachable": False,
        "base_url": base_url,
        "models": [],
        "selected_model": selected,
        "model_installed": False,
    }
    try:
        models = _fetch_ollama_models(base_url, timeout=2.0)
    except Exception as exc:
        status["error"] = str(exc)
        return status
    status.update(reachable=True, models=list(models), model_installed=_with_tag(selected) in models)
    return status


# Result of the last real call with one exact setup: {setup: LLMError or None}
_last_call: Dict[Tuple[str, ...], Optional[LLMError]] = {}

# The model answered, just not usefully. The connection itself works.
_ANSWERED_CODES = {"invalid_output", "too_long", "prompt_too_long"}

_SHORT_PROBLEM = {
    "offline": "Server not reachable",
    "unauthorized": "API key rejected",
    "model_missing": "Model not found",
    "busy": "Server busy",
    "timeout": "No answer in time",
}


def _base_url(provider: str) -> str:
    url = runtime_llm_config.ollama_base_url if provider == "ollama" else runtime_llm_config.api_base_url
    return url.rstrip("/")


def _setup(provider: str) -> Tuple[str, ...]:
    if provider == "ollama":
        return (provider, _base_url(provider), runtime_llm_config.ollama_model)
    return (provider, _base_url(provider), runtime_llm_config.api_model, runtime_llm_config.api_key)


def get_provider_status() -> Dict[str, Any]:
    """`active_ready` is true only after a real call with exactly this setup got an answer."""
    ollama = check_ollama_status()
    provider = runtime_llm_config.llm_provider
    api_configured = bool(runtime_llm_config.api_key.strip())
    if provider == "ollama":
        ready = ollama["model_installed"]
        problem = (
            None
            if ready
            else "Ollama offline"
            if not ollama["reachable"]
            else f"Model not installed: {ollama['selected_model']}"
        )
    else:
        ready = api_configured
        problem = None if ready else "No API key"
    detail = problem
    tested = _setup(provider) in _last_call
    if ready and not tested:
        ready, problem, detail = False, "Not tested yet", "No call has been made with these settings yet."
    elif ready and (error := _last_call[_setup(provider)]) is not None:
        ready, problem, detail = False, _SHORT_PROBLEM.get(error.code, "Last call failed"), error.message
    return {
        "active_provider": provider,
        "active_ready": ready,
        "tested": tested,
        "problem": problem,
        "problem_detail": detail,
        "ollama": ollama,
        "api": {
            "base_url": runtime_llm_config.api_base_url,
            "model": runtime_llm_config.api_model,
            "configured": api_configured,
        },
    }


def _error_text(body: str) -> str:
    """The readable message inside {"error": {"message": ...}}, also when wrapped in a list."""
    try:
        data = json.loads(body)
        data = data[0] if isinstance(data, list) else data
        error = data["error"]
        return str(error["message"] if isinstance(error, dict) else error)[:300]
    except (ValueError, KeyError, IndexError, TypeError):
        return "no readable message (is the address right?)" if "<html" in body.lower() else body[:300]


def _post(url: str, payload: Dict[str, Any], timeout: float, reply: _Reply, headers: Dict[str, str] | None = None) -> Any:
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload, headers=headers)
            for wait in BUSY_WAITS:
                if resp.status_code not in (429, 503):
                    break
                time.sleep(wait)
                resp = client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException as exc:
        raise LLMError("timeout", f"The model did not answer within {timeout:.0f} s.") from exc
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise LLMError("offline", f"Could not reach the LLM server: {exc}") from exc

    reply.raw = resp.text
    if resp.status_code in (401, 403):
        raise LLMError("unauthorized", f"{url} rejected the API key (HTTP {resp.status_code}).")
    if resp.status_code in (429, 503):
        raise LLMError("busy", f"The LLM server is busy or its limit is reached (HTTP {resp.status_code}): {_error_text(resp.text)}")
    low = resp.text.lower()
    if resp.status_code >= 400 and "context" in low and ("exceed" in low or "longer" in low):
        raise LLMError(
            "prompt_too_long",
            "The text is too long for the model's context limit. Raise OLLAMA_NUM_CTX in backend/.env "
            f"(now {settings.ollama_num_ctx}) and restart, or use a shorter text. Nothing was cut.",
        )
    if resp.status_code >= 400:
        code = "model_missing" if resp.status_code == 404 else "http_error"
        raise LLMError(code, f"The LLM server answered HTTP {resp.status_code}: {_error_text(resp.text)}")
    try:
        return resp.json()
    except ValueError as exc:
        raise LLMError("invalid_output", "The LLM server did not answer with JSON.") from exc


def _call_ollama(
    model: str, messages: List[Dict[str, str]], temperature: float, timeout: float, reply: _Reply, schema: Optional[Dict[str, Any]]
) -> None:
    base_url = runtime_llm_config.ollama_base_url.rstrip("/")
    try:
        installed = _fetch_ollama_models(base_url, timeout=5.0)
    except Exception as exc:
        raise LLMError("offline", f"Ollama is not reachable at {base_url}. Start it with 'ollama serve'.") from exc
    exact = _with_tag(model)
    if exact not in installed:
        names = ", ".join(installed) or "none"
        raise LLMError(
            "model_missing",
            f"The model '{model}' is not installed in Ollama. Installed: {names}. Pick one in Settings.",
        )
    reply.model_version = installed[exact]
    reply.num_ctx = settings.ollama_num_ctx
    data = _post(
        f"{base_url}/api/chat",
        {
            "model": model,
            "format": schema or "json",
            "stream": False,
            # By default Ollama silently drops the start of a prompt that is too long, which
            # is where our instructions are. These two make it return an error instead.
            "truncate": False,
            "shift": False,
            # Newer models "think" by default, for minutes and outside our answer format.
            # Models that can't think ignore this.
            "think": False,
            "options": {"temperature": temperature, "num_ctx": settings.ollama_num_ctx, "num_predict": MAX_ANSWER_TOKENS},
            "messages": messages,
        },
        timeout,
        reply,
    )
    try:
        reply.content = data["message"]["content"] or ""
    except (KeyError, TypeError) as exc:
        raise LLMError("invalid_output", "Ollama's answer held no message.") from exc
    reply.prompt_tokens = data.get("prompt_eval_count")
    if data.get("done_reason") == "length" and (data.get("eval_count") or 0) >= MAX_ANSWER_TOKENS:
        raise LLMError("too_long", f"{model} kept writing and was stopped after {MAX_ANSWER_TOKENS} tokens.")
    if data.get("done_reason") == "length":
        raise LLMError(
            "too_long",
            f"The answer was cut off at the context limit ({settings.ollama_num_ctx} tokens). "
            "Raise OLLAMA_NUM_CTX in backend/.env.",
        )


def _call_openai_compat(
    model: str, messages: List[Dict[str, str]], temperature: float, timeout: float, reply: _Reply, schema: Optional[Dict[str, Any]]
) -> None:
    # `schema` is not sent: many compatible servers only know "json_object". The validator still checks the answer.
    api_key = runtime_llm_config.api_key.strip()
    if not api_key:
        raise LLMError("no_api_key", "No API key is set for the cloud provider. Add one in Settings.")
    data = _post(
        f"{runtime_llm_config.api_base_url.rstrip('/')}/chat/completions",
        {
            "model": model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": messages,
        },
        timeout,
        reply,
        headers={"Authorization": f"Bearer {api_key}"},
    )
    try:
        reply.content = data["choices"][0]["message"]["content"] or ""
        reply.model_version = str(data.get("model") or "")
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise LLMError("invalid_output", "The API's answer held no message.") from exc


def _redact(text: str) -> str:
    key = runtime_llm_config.api_key.strip()
    return text.replace(key, "[API KEY]") if key else text


def generate_json(
    system_prompt: str,
    user_prompt: str,
    *,
    purpose: str,
    validate: Callable[[Dict[str, Any]], T],
    temperature: float = DEFAULT_TEMPERATURE,
    timeout: float = DEFAULT_TIMEOUT,
    schema: Optional[Dict[str, Any]] = None,
) -> Tuple[T, str]:
    """
    Ask the selected LLM one question and return (validated_result, provider_label).

    `validate` turns the parsed JSON into the caller's result and raises
    ValueError, TypeError or KeyError when the answer is unusable.
    `schema` (JSON Schema) makes Ollama produce exactly those fields.
    Raises LLMError on any failure.

    Do not call this inside an open `get_conn()` block: the call is logged on a
    connection of its own, and SQLite allows one writer at a time.
    """
    provider = runtime_llm_config.llm_provider
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    reply = _Reply()
    error: Optional[LLMError] = None
    result: Any = None
    started = time.monotonic()
    setup = _setup(provider)

    if provider == "ollama":
        model, label, call = runtime_llm_config.ollama_model, "ollama", _call_ollama
    else:
        model, label, call = runtime_llm_config.api_model, "api", _call_openai_compat

    try:
        call(model, messages, temperature, timeout, reply, schema)
        parsed = _extract_json_block(reply.content)
        if parsed is None:
            raise LLMError("invalid_output", f"{model} did not return valid JSON.")
        try:
            result = validate(parsed)
        except (ValueError, TypeError, KeyError) as exc:
            raise LLMError("invalid_output", f"{model} returned an incomplete answer: {exc}") from exc
    except LLMError as exc:
        exc.message = _redact(exc.message)
        error = exc
    _last_call[setup] = None if error is None or error.code in _ANSWERED_CODES else error

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO llm_calls (
                created_at, purpose, provider, model, model_version, temperature,
                messages_json, raw_response, ok, error_code, error_message, duration_ms, num_ctx, prompt_tokens, base_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                utc_now_iso(),
                purpose,
                label,
                model,
                reply.model_version,
                temperature,
                json.dumps(messages, ensure_ascii=False),
                _redact(reply.raw),
                0 if error else 1,
                error.code if error else None,
                error.message if error else None,
                round((time.monotonic() - started) * 1000),
                reply.num_ctx,
                reply.prompt_tokens,
                _base_url(provider),
            ),
        )

    if error:
        raise error
    return result, f"{label}:{model}"


def test_connection() -> Dict[str, Any]:
    """One tiny real call with the current settings; the outcome is in the returned status."""
    try:
        generate_json(
            "You test a connection. Answer with JSON.",
            'Answer with this JSON object: {"ok": true}',
            purpose="test",
            validate=lambda raw: raw,
            timeout=90.0,
        )
    except LLMError:
        pass  # recorded in _last_call
    return get_provider_status()


test_connection.__test__ = False  # not a pytest test


# ---- small helpers for validators ----


def require_text(raw: Dict[str, Any], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' is missing")
    return value.strip()


def require_english(raw: Dict[str, Any], key: str) -> str:
    """Local models may drift into the article's language, or into their own, on long texts."""
    text = require_text(raw, key)
    letters = [ch for ch in text if ch.isalpha()]
    foreign = [ch for ch in letters if not unicodedata.name(ch, "").startswith("LATIN")]
    if len(foreign) * 5 > len(letters):
        script = unicodedata.name(foreign[0], "another script").split()[0]
        script = {"CJK": "Chinese characters", "CYRILLIC": "Cyrillic"}.get(script, script.title())
        raise ValueError(f"'{key}' is in {script}, not in English")
    return text


def require_number(raw: Dict[str, Any], key: str) -> float:
    value = raw.get(key)
    if isinstance(value, bool) or value is None:
        raise ValueError(f"'{key}' is missing")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' is not a number") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError(f"'{key}' is not a number")
    return number


def require_between(raw: Dict[str, Any], key: str, lo: float, hi: float) -> float:
    """Out-of-range numbers usually mean the model used another scale (80 for 0.8), so they are refused."""
    number = require_number(raw, key)
    if not lo <= number <= hi:
        raise ValueError(f"'{key}' is {number:g}, outside {lo:g} to {hi:g}")
    return number


def text_list(raw: Dict[str, Any], key: str, limit: int) -> List[str]:
    value = raw.get(key) or []
    if not isinstance(value, list):
        raise ValueError(f"'{key}' is not a list")
    return [str(x).strip() for x in value if str(x).strip()][:limit]
