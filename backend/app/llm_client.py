"""OpenRouter client wrapper and structured JSON helpers.

All calls go to the OpenAI-compatible endpoint at `LLM_BASE_URL` (OpenRouter).
Reasoning is disabled on every call (`reasoning: {"enabled": false}`) so the
model returns only the answer text, with no hidden thinking tokens.
"""

from __future__ import annotations

import json
import re
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

LLM_MAX_TOKENS: int = 8192
LLM_TIMEOUT_SECONDS: int = 120

_FENCE_RE = re.compile(r"```[A-Za-z0-9_+-]*\s*\n?(.*?)```", re.DOTALL)

TModel = TypeVar("TModel", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when the LLM call fails or its output cannot be used."""


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    """Return a shared OpenAI client pointed at OpenRouter."""
    global _client
    if not LLM_API_KEY:
        raise LLMError("LLM_API_KEY is not set. Add your OpenRouter key to `.env`.")
    if _client is None:
        _client = OpenAI(
            base_url=LLM_BASE_URL,
            api_key=LLM_API_KEY,
            timeout=LLM_TIMEOUT_SECONDS,
        )
    return _client


def chat(
    system: str,
    user: str,
    *,
    max_tokens: int = LLM_MAX_TOKENS,
    temperature: float = 0.2,
) -> str:
    """Send one system/user chat request and return the reply text.

    Reasoning is turned off so only the final answer is returned. Raises
    `LLMError` on missing key, request failure, or an empty reply.
    """
    client: OpenAI = _get_client()
    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
            extra_body={"reasoning": {"enabled": False}},
        )
    except Exception as error:  # SDK raises several network/API error types.
        raise LLMError(f"LLM request failed: {error}") from error

    if not response.choices:
        raise LLMError("LLM returned no choices")
    content: str | None = response.choices[0].message.content
    if content is None or not content.strip():
        raise LLMError("LLM returned an empty response")
    return content.strip()


def extract_json_block(text: str) -> str:
    """Return the first balanced `{...}` object in `text`.

    Code fences and any text before or after the object are ignored. Raises
    `LLMError` when no complete object is found.
    """
    fenced = _FENCE_RE.search(text)
    candidate: str = fenced.group(1).strip() if fenced is not None else text.strip()
    start: int = candidate.find("{")
    if start == -1:
        raise LLMError("No JSON object found in LLM reply")

    depth: int = 0
    in_string: bool = False
    escaped: bool = False
    for index in range(start, len(candidate)):
        char: str = candidate[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return candidate[start : index + 1]
    raise LLMError("JSON object in LLM reply is not closed")


def chat_json(
    system: str,
    user: str,
    schema: type[TModel],
    *,
    max_tokens: int = LLM_MAX_TOKENS,
) -> TModel:
    """Ask for JSON and validate it against a Pydantic schema.

    Retries once with the validation errors when the reply is not valid JSON
    or does not match the schema. Raises `LLMError` after the second failure.
    """
    prompt: str = user
    last_error: str = ""
    last_raw: str = ""
    for _attempt in range(2):
        raw: str = chat(system, prompt, max_tokens=max_tokens)
        last_raw = raw
        try:
            data: object = json.loads(extract_json_block(raw))
            return schema.model_validate(data)
        except (LLMError, json.JSONDecodeError, ValidationError, ValueError) as error:
            last_error = str(error)
            prompt = (
                f"{user}\n\nYour previous reply was not valid.\n"
                f"Error:\n{last_error}\n\n"
                f"Previous reply:\n{raw[:4000]}\n\n"
                f"Fix the problems and return only the corrected JSON object."
            )
    raise LLMError(
        f"LLM did not return valid {schema.__name__} JSON after 2 tries: {last_error}\n"
        f"Last reply (cut):\n{last_raw[:1000]}"
    )


def strip_code_fence(text: str, language: str = "") -> str:
    """Remove a markdown code fence from a code reply.

    Takes the content of the first fenced block, or returns the text trimmed
    when no fence is found. Leading lines that repeat the fence marker are
    dropped as well.
    """
    stripped: str = text.strip()
    fenced = _FENCE_RE.search(stripped)
    if fenced is not None:
        stripped = fenced.group(1).strip()
    lines: list[str] = stripped.splitlines()
    while lines and lines[0].strip().startswith("```"):
        lines.pop(0)
    while lines and lines[-1].strip().startswith("```"):
        lines.pop()
    result: str = "\n".join(lines).strip()
    if language and result.lower().startswith(language.lower()):
        # A stray plain word like "verilog" on the first line before the code.
        first_line: str = result.splitlines()[0].strip()
        if first_line.lower() == language.lower():
            result = "\n".join(result.splitlines()[1:]).strip()
    return result + ("\n" if result else "")
