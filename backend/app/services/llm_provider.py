from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from ..config import runtime_llm_config


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    # Try fenced JSON block or first {...} object
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1))
        except Exception:
            pass

    brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group(1))
        except Exception:
            pass

    return None


def check_ollama_status() -> Dict[str, Any]:
    base_url = runtime_llm_config.ollama_base_url.rstrip("/")
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(f"{base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return {
                "reachable": True,
                "base_url": base_url,
                "models": models,
                "selected_model": runtime_llm_config.ollama_model,
            }
    except Exception as exc:
        return {
            "reachable": False,
            "base_url": base_url,
            "models": [],
            "selected_model": runtime_llm_config.ollama_model,
            "error": str(exc),
        }


def get_provider_status() -> Dict[str, Any]:
    ollama = check_ollama_status()
    provider = runtime_llm_config.llm_provider
    api_configured = bool(runtime_llm_config.api_key.strip())
    active_ready = ollama["reachable"] if provider == "ollama" else api_configured
    return {
        "active_provider": provider,
        "active_ready": active_ready,
        "fallback_active": not active_ready,
        "ollama": ollama,
        "api": {
            "base_url": runtime_llm_config.api_base_url,
            "model": runtime_llm_config.api_model,
            "configured": api_configured,
        },
    }


def generate_json(
    system_prompt: str,
    user_prompt: str,
    timeout: float = 90.0,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Call the configured LLM (local Ollama by default, or optional OpenAI-compatible API).
    Returns (parsed_json_or_none, provider_label).
    """
    provider = runtime_llm_config.llm_provider

    if provider == "ollama":
        base_url = runtime_llm_config.ollama_base_url.rstrip("/")
        model = runtime_llm_config.ollama_model
        # Auto-pick first installed model if requested model isn't pulled yet
        status = check_ollama_status()
        if not status["reachable"]:
            return None, "heuristic-fallback (ollama offline)"
        installed: List[str] = status["models"]
        if installed and model not in installed:
            # Prefer a matching prefix if present, else first available local model
            prefix_match = next((m for m in installed if m.startswith(model.split(":")[0])), None)
            model = prefix_match or installed[0]
        elif not installed:
            return None, "heuristic-fallback (no ollama models pulled)"

        payload = {
            "model": model,
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.2},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(f"{base_url}/api/chat", json=payload)
                resp.raise_for_status()
                content = resp.json().get("message", {}).get("content", "")
                parsed = _extract_json_block(content)
                if parsed is not None:
                    return parsed, f"ollama:{model}"
        except Exception:
            return None, "heuristic-fallback (ollama error)"
        return None, "heuristic-fallback (invalid json)"

    if provider == "openai_compat":
        api_key = runtime_llm_config.api_key.strip()
        if not api_key:
            return None, "heuristic-fallback (no api key)"
        base_url = runtime_llm_config.api_base_url.rstrip("/")
        model = runtime_llm_config.api_model
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = _extract_json_block(content)
                if parsed is not None:
                    return parsed, f"api:{model}"
        except Exception:
            return None, "heuristic-fallback (api error)"
        return None, "heuristic-fallback (invalid json)"

    return None, "heuristic-fallback"
