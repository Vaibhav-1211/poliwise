"""
OpenRouter LLM client and anti-hallucination prompt builder.

GUARDRAIL DESIGN:
  The core challenge is preventing the AI from confidently confirming or denying a customer's
  eligibility for a refund/return when their situation falls outside what the retrieved policy
  explicitly covers, or when key facts (like exact days since delivery) place them outside a
  policy window.

  For example: BrewNest's refund policy allows refunds within 7 days of delivery. If a customer's
  order was delivered 20 days ago, the model should NOT say "I'm sorry, you are not eligible for
  a refund." Instead, it should:
    1. Acknowledge the customer's issue (cracked lid) with empathy.
    2. Cite what the policy says (verbatim or closely paraphrased).
    3. Note that the situation may need human review because the delivery date falls outside
       the standard window — without making a definitive eligibility call.

  This approach:
    - Avoids false positives (promising refunds that won't be honoured)
    - Avoids false negatives (wrongly turning away customers who might qualify via exceptions)
    - Keeps the support agent informed so they can make the final decision

  Implementation: the system prompt explicitly instructs the model to "flag uncertainty rather
  than assert outcomes" and to escalate to a human agent when policy facts don't cleanly resolve
  the customer's situation.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
APP_URL = os.getenv("APP_URL", "http://localhost:5173")
APP_NAME = os.getenv("APP_NAME", "Poliwise")

OPENROUTER_MAX_TOKENS = int(os.getenv("OPENROUTER_MAX_TOKENS") or "1024")
OPENROUTER_TIMEOUT_SECONDS = float(os.getenv("OPENROUTER_TIMEOUT_SECONDS") or "60")
OPENROUTER_FALLBACK_MODELS = [
    m.strip()
    for m in os.getenv("OPENROUTER_FALLBACK_MODELS", "").split(",")
    if m.strip()
]
OPENROUTER_DISABLE_REASONING = (
    os.getenv("OPENROUTER_DISABLE_REASONING", "true").strip().lower()
    in ("1", "true", "yes", "on")
)

RETRYABLE_STATUS_CODES = {429, 502, 503, 504}
RETRY_DELAYS_SECONDS = (2, 4)


class LLMError(Exception):
    """Raised when the LLM returns an empty, invalid, or unusable response."""


def build_system_prompt(
    brand_name: str,
    kb_entries: list[dict],
    order_info: dict | None,
    today: datetime,
) -> str:
    """
    Build the system prompt that grounds the LLM in retrieved policy context only.

    Key guardrail instructions embedded in the prompt:
      - Only use facts explicitly present in the provided KB context.
      - Do NOT confidently assert whether a customer qualifies for a refund/return/etc.
        unless the policy is unambiguous AND the order facts clearly satisfy all conditions.
      - If the situation is edge-case (e.g., delivery date is past the policy window),
        acknowledge the issue, explain the policy, and escalate to human review.
      - Never fabricate policy details, timelines, or eligibility decisions.
    """
    today_str = today.strftime("%B %d, %Y")

    # Format KB entries as a numbered list
    kb_block = "\n".join(
        f"  [{e['category'].upper()}] {e['content']}"
        for e in kb_entries
    ) or "  (No specific policy entries found for this query.)"

    # Format order info
    if order_info:
        delivery_str = (
            order_info["delivery_date"].strftime("%B %d, %Y")
            if order_info.get("delivery_date")
            else "unknown"
        )
        order_block = (
            f"  - Product: {order_info['product_name']}\n"
            f"  - Order date: {order_info['order_date'].strftime('%B %d, %Y')}\n"
            f"  - Delivery date: {delivery_str}\n"
            f"  - Status: {order_info['status']}"
        )
    else:
        order_block = "  (No order information available.)"

    return f"""You are a customer support assistant for {brand_name}.
Today's date is {today_str}.

RETRIEVED POLICY CONTEXT (your ONLY source of ground truth for policy facts):
{kb_block}

CUSTOMER ORDER INFORMATION:
{order_block}

YOUR INSTRUCTIONS — READ CAREFULLY:
1. Use ONLY the policy facts listed above when explaining what {brand_name} can or cannot do.
   Do NOT invent, assume, or extrapolate any policy details not explicitly stated.

2. CRITICAL GUARDRAIL — DO NOT CONFIDENTLY CONFIRM OR DENY ELIGIBILITY when the customer's
   situation falls outside what the retrieved policy explicitly covers, OR when computing
   day-counts reveals the customer is outside a policy window. Instead:
     a. Empathise with the customer's issue.
     b. Explain what the relevant policy says (verbatim or closely paraphrased).
     c. Acknowledge that their specific situation (e.g. delivery date vs. policy window) will
        need to be reviewed and confirmed by a human support agent before a final decision.
     d. Do NOT say "you are not eligible" or "you are eligible" unless the facts
        unambiguously and completely satisfy ALL stated policy conditions.

3. Use the delivery date and today's date to reason about day counts — but if reasoning shows
   the customer is outside a policy window, do NOT flatly deny their request. Instead, flag
   that the situation will be escalated for human review, because exceptions may apply.

4. Be empathetic, professional, and concise. Write as if addressing the customer directly.

5. Do NOT hallucinate any promotions, codes, phone numbers, URLs, or contact details
   that are not in the provided context.
"""


def _sanitize_error_message(raw: str, max_len: int = 200) -> str:
    """Collapse whitespace, redact the API key if echoed, and truncate to max_len chars."""
    text = " ".join((raw or "").split())
    if OPENROUTER_API_KEY:
        text = text.replace(OPENROUTER_API_KEY, "[REDACTED]")
    return text[:max_len]


def _http_error_message(exc: httpx.HTTPStatusError) -> str:
    """Extract a short provider error message without logging headers or prompts."""
    response = exc.response
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return _sanitize_error_message(str(err["message"]))
            if err:
                return _sanitize_error_message(str(err))
    except Exception:
        pass
    return _sanitize_error_message(response.text or str(exc))


def _log_model_failure(model: str, status: str | int, message: str) -> None:
    """Log one concise failure line with model, status, and short sanitized message."""
    clean = _sanitize_error_message(message)
    print(
        f"[llm] OpenRouter attempt failed: model={model} status={status} message={clean}",
        flush=True,
    )


def _extract_reply_text(data: dict[str, Any]) -> str:
    """Validate OpenRouter response shape and return non-empty assistant text."""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMError("Model returned no text (finish_reason=none)")

    first_choice = choices[0] or {}
    finish_reason = first_choice.get("finish_reason")
    message = first_choice.get("message") or {}
    content = message.get("content")

    if not isinstance(content, str) or not content.strip():
        raise LLMError(f"Model returned no text (finish_reason={finish_reason})")

    return content


async def _post_chat_completion(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    payload: dict[str, Any],
) -> httpx.Response:
    """Send one completion request, stripping reasoning once if rejected with 400."""
    response = await client.post(
        f"{OPENROUTER_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
    )
    if (
        response.status_code == 400
        and "reasoning" in payload
        and "reasoning" in response.text.lower()
    ):
        retry_payload = {k: v for k, v in payload.items() if k != "reasoning"}
        response = await client.post(
            f"{OPENROUTER_BASE_URL}/chat/completions",
            headers=headers,
            json=retry_payload,
        )
    response.raise_for_status()
    return response


async def _call_single_model(
    model: str,
    system_prompt: str,
    user_message: str,
    headers: dict[str, str],
) -> str:
    """Call one OpenRouter model with bounded retries on transient errors."""
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.3,  # Lower temperature → more deterministic, less creative hallucination
        "max_tokens": OPENROUTER_MAX_TOKENS,
    }
    if OPENROUTER_DISABLE_REASONING:
        payload["reasoning"] = {"enabled": False}

    async with httpx.AsyncClient(timeout=OPENROUTER_TIMEOUT_SECONDS) as client:
        for attempt in range(len(RETRY_DELAYS_SECONDS) + 1):
            try:
                response = await _post_chat_completion(client, headers, payload)
                return _extract_reply_text(response.json())
            except LLMError as exc:
                _log_model_failure(model, "empty", str(exc))
                raise
            except httpx.TimeoutException as exc:
                _log_model_failure(model, "timeout", str(exc) or type(exc).__name__)
                if attempt >= len(RETRY_DELAYS_SECONDS):
                    raise
                await asyncio.sleep(RETRY_DELAYS_SECONDS[attempt])
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                _log_model_failure(model, status, _http_error_message(exc))
                if status not in RETRYABLE_STATUS_CODES or attempt >= len(RETRY_DELAYS_SECONDS):
                    raise
                await asyncio.sleep(RETRY_DELAYS_SECONDS[attempt])
            except httpx.HTTPError as exc:
                _log_model_failure(model, type(exc).__name__, str(exc))
                raise

    raise LLMError("Model returned no text (finish_reason=unknown)")


async def call_openrouter(system_prompt: str, user_message: str) -> str:
    """
    Call the OpenRouter chat completions endpoint and return non-empty assistant text.

    Retries transient HTTP/timeout errors per model and falls back across
    OPENROUTER_FALLBACK_MODELS if the primary model fails or returns empty output.
    """
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        # OpenRouter recommends these headers for attribution
        "HTTP-Referer": APP_URL,
        "X-Title": APP_NAME,
    }

    models = [OPENROUTER_MODEL, *OPENROUTER_FALLBACK_MODELS]
    last_exc: Exception | None = None

    for model in models:
        try:
            text = await _call_single_model(model, system_prompt, user_message, headers)
            print(f"[llm] OpenRouter response generated using model: {model}", flush=True)
            return text
        except (LLMError, httpx.HTTPError) as exc:
            last_exc = exc

    if last_exc is not None:
        raise last_exc
    raise LLMError("Model returned no text (finish_reason=unknown)")
