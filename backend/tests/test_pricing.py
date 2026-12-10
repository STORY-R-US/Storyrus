"""Tabela de preço: imagem OpenAI, tokens de texto e vídeo."""

from app.services import pricing


def test_image_cost_flat_without_usage():
    assert pricing.image_cost(None) == pricing.settings.price_openai_image_usd
    assert pricing.image_cost({}) == pricing.settings.price_openai_image_usd


def test_text_cost_openai_tokens():
    # 1M in + 1M out = 2 + 8
    assert pricing.text_cost({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}) == 10.0
    assert pricing.text_cost({"input_tokens": 1_000_000, "output_tokens": 1_000_000}) == 10.0
    assert pricing.text_cost({}) == 0.0


def test_video_cost_per_second():
    assert pricing.video_cost(10) == 1.0
    assert pricing.video_cost(0) == 0.0
    assert pricing.video_cost(None) == 0.0


def test_add_usd_ignores_none():
    unit = pricing.settings.price_openai_image_usd
    assert pricing.add_usd(unit, None, unit) == round(unit * 2, 6)


def test_openai_image_cost_flat():
    assert pricing.openai_image_cost(None) == pricing.settings.price_openai_image_usd


def test_estimate_job_usd_video_and_avatar():
    unit = pricing.openai_image_cost(None)
    assert pricing.estimate_job_usd("VIDEO") == pricing.video_cost(5)
    # Avatar = geracao + refine tipico
    assert abs(pricing.estimate_job_usd("AVATAR") - (unit * 2.0)) < 1e-9


def test_image_cost_uses_real_tokens_of_the_production_model():
    """09/12/2026: antes era US$ 0,04 fixo; agora pelos tokens que a OpenAI informa."""
    usage = {
        "input_tokens": 6_000,
        "input_tokens_details": {"text_tokens": 1_000, "image_tokens": 5_000},
        "output_tokens": 4_000,
    }
    # 1000 × 5 + 5000 × 8 + 4000 × 30, por 1M tokens
    assert pricing.openai_image_cost(usage, "gpt-image-2.6-sunburst") == 0.165
    # Sem detalhe da entrada: conta tudo como imagem, para não subestimar.
    plain = {"input_tokens": 6_000, "output_tokens": 4_000}
    assert pricing.openai_image_cost(plain, "gpt-image-2.6-sunburst") == 0.168
    # Tokens em cache saem mais baratos.
    cached = {
        **usage,
        "input_tokens_details": {**usage["input_tokens_details"], "cached_tokens": 5_000},
    }
    assert pricing.openai_image_cost(cached, "gpt-image-2.6-sunburst") == 0.135


def test_image_cost_of_unknown_model_uses_the_configured_token_prices(monkeypatch):
    monkeypatch.setattr(pricing.settings, "price_openai_image_input_per_mtok", 10.0)
    monkeypatch.setattr(pricing.settings, "price_openai_image_output_per_mtok", 40.0)
    usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert pricing.openai_image_cost(usage, "modelo-novo") == 50.0


def test_text_cost_uses_model_prices_and_cache_discount():
    usage = {
        "prompt_tokens": 1_000_000,
        "prompt_tokens_details": {"cached_tokens": 500_000},
        "completion_tokens": 1_000_000,
    }
    # gpt-4.1: 0,5M × 2 + 0,5M × 0,5 + 1M × 8
    assert pricing.text_cost(usage, "gpt-4.1") == 9.25
    assert pricing.text_cost(usage, "gpt-4.1-2025-04-14") == 9.25
    assert pricing.text_cost({"prompt_tokens": 1_000_000}, "gpt-5.5") == 5.0
