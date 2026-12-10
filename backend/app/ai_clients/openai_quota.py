"""Conta OpenAI sem credito. Rate limit (429 de cota momentanea) nao entra aqui."""

from __future__ import annotations

_CREDIT_MARKERS = (
    "insufficient_quota",
    "billing_hard_limit",
    "exceeded your current quota",
    "check your plan and billing",
    "billing_not_active",
)


def openai_credits_exhausted(status_code: int | None, body: str | None) -> bool:
    """True quando a resposta da OpenAI e saldo/plano esgotado, nao fila cheia."""
    if status_code == 402:
        return True
    lower = (body or "").lower()
    return any(marker in lower for marker in _CREDIT_MARKERS)


# 09/12/2026 (pedido do André): sem crédito na OpenAI, o cliente vê "serviço
# temporariamente indisponível, volte mais tarde". O código no começo da mensagem
# chega ao erro do job e o site troca pelo aviso.
CREDITS_CODE = "AI_CREDITS_EXHAUSTED"
UNAVAILABLE_MESSAGE = (
    "O serviço está temporariamente indisponível. Volte mais tarde para continuar o seu livro."
)


def credits_exhausted_error(status_code: int | None, body: str | None) -> bool:
    from app.ai_clients.resilience import billing_exhausted

    return openai_credits_exhausted(status_code, body) or billing_exhausted(body or "")


def is_credits_error(exc: BaseException | str | None) -> bool:
    return CREDITS_CODE in str(exc or "")
