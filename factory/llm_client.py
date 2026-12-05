"""Optional LLM synthesis client using environment-variable API credentials."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import RepoSnapshot


@dataclass(frozen=True)
class LLMProviderConfig:
    """Resolved LLM provider configuration from environment variables."""

    provider: str
    model: str
    api_key_env: str
    available: bool


def detect_llm_provider() -> LLMProviderConfig:
    """Detect configured LLM provider strictly from standard environment variables."""
    if os.environ.get("GEMINI_API_KEY"):
        return LLMProviderConfig(
            provider="gemini",
            model=os.environ.get("TASK_FACTORY_MODEL", "gemini-2.5-flash"),
            api_key_env="GEMINI_API_KEY",
            available=True,
        )
    if os.environ.get("OPENAI_API_KEY"):
        return LLMProviderConfig(
            provider="openai",
            model=os.environ.get("TASK_FACTORY_MODEL", "gpt-4.1-mini"),
            api_key_env="OPENAI_API_KEY",
            available=True,
        )
    if os.environ.get("ANTHROPIC_API_KEY"):
        return LLMProviderConfig(
            provider="anthropic",
            model=os.environ.get("TASK_FACTORY_MODEL", "claude-sonnet-4-20250514"),
            api_key_env="ANTHROPIC_API_KEY",
            available=True,
        )
    return LLMProviderConfig(
        provider="deterministic-ast",
        model="ast-blueprint-synthesizer",
        api_key_env="NONE",
        available=False,
    )


def build_feature_proposal_prompt(snapshot: RepoSnapshot, axis: str, subsystem: str) -> str:
    """Construct a repository-grounded prompt for LLM-assisted feature task synthesis."""
    symbols_preview = {
        path: snapshot.symbol_index.get(path, [])[:12]
        for path in snapshot.python_files
        if subsystem in path or path.endswith("__init__.py")
    }
    return (
        f"Repository: {snapshot.repo_slug} @ {snapshot.base_commit} (tag {snapshot.tag})\n"
        f"Variation Axis: {axis}\n"
        f"Target Subsystem: {subsystem}\n"
        f"Indexed Symbols: {json.dumps(symbols_preview, indent=2)}\n\n"
        "Propose one realistic new feature-development task (never a bug fix) that:\n"
        "1. Does not exist upstream at this commit.\n"
        "2. Introduces clear behavioral rules and edge cases testable via pytest.\n"
        "3. Preserves all existing regression tests without breaking backwards compatibility.\n"
        "Return strict JSON with keys: title, summary, instruction_md, target_files, acceptance_tests."
    )


def query_llm_json(prompt: str, config: LLMProviderConfig, timeout: float = 30.0) -> dict | None:
    """Optionally call OpenAI or Gemini REST endpoints using env var keys."""
    if not config.available:
        return None

    api_key = os.environ.get(config.api_key_env, "")
    if not api_key:
        return None

    try:
        if config.provider == "openai":
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": config.model,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {
                                "role": "system",
                                "content": "You design deterministic coding benchmark tasks for pallets/click. Output valid JSON only.",
                            },
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.2,
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                return json.loads(payload["choices"][0]["message"]["content"])

        if config.provider == "gemini":
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{config.model}:generateContent?key={api_key}"
            )
            req = urllib.request.Request(
                url,
                data=json.dumps(
                    {
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                text = payload["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)
    except (urllib.error.URLError, KeyError, json.JSONDecodeError, TimeoutError):
        return None
    return None
