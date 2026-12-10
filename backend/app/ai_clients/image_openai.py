"""ImageProvider: OpenAI GPT Image.

Avatar, cena, realistic e refine_* usam a Images API (generations/edits).
Sem Gemini, Fal ou PuLID neste caminho.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import re

import httpx

from app.ai_clients.base import ImageResult, ProviderError
from app.ai_clients.book_prompts import (
    AVATAR_PROMPT,
    REFINE_IDENTITY_AVATAR_PROMPT,
    REFINE_IDENTITY_PROMPT,
    REFINE_SCENE_PROMPT,
    SCENE_GEN_PREFIX,
)
from app.ai_clients.openai_quota import CREDITS_CODE, credits_exhausted_error
from app.ai_clients.request_journal import client_request_id as reserve_request_id
from app.ai_clients.request_journal import journaled
from app.ai_clients.resilience import billing_exhausted
from app.config import settings
from app.observability.opik_trace import track, update_span
from app.services import cartoon_style
from app.services.pricing import openai_image_cost

logger = logging.getLogger(__name__)

_OPENAI_BASE = "https://api.openai.com/v1"
_TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})


def _error_from_response(
    resp: httpx.Response, *, client_request_id: str | None = None
) -> ProviderError:
    raw_body = resp.text or ""
    try:
        payload = resp.json()
    except (ValueError, TypeError):
        payload = None

    api_error = payload.get("error") if isinstance(payload, dict) else None
    request_id = str(resp.headers.get("x-request-id") or "").strip()
    if isinstance(api_error, dict):
        message = str(api_error.get("message") or "")
        request_id = request_id or str(api_error.get("request_id") or "").strip()
        if not request_id:
            match = re.search(r"\breq_[A-Za-z0-9]+\b", message)
            request_id = match.group(0) if match else ""
        details = {"request_id": request_id} if request_id else {}
        details.update(
            {
                key: api_error[key]
                for key in ("type", "code", "param", "moderation_details")
                if key in api_error and api_error[key] is not None
            }
        )
        if message:
            details["message"] = message[:1000]
        body = json.dumps(details, ensure_ascii=False, separators=(",", ":"))[:1600]
    else:
        body = raw_body[:300]
    credits = credits_exhausted_error(resp.status_code, body)
    transient = (
        resp.status_code in _TRANSIENT_STATUS and not billing_exhausted(body) and not credits
    )
    retry_safe = transient and resp.status_code == 429
    return ProviderError(
        f"{CREDITS_CODE}: OpenAI {resp.status_code}: {body}"
        if credits
        else f"OpenAI {resp.status_code}: {body}",
        transient=transient,
        status_code=resp.status_code,
        retry_safe=retry_safe,
        outcome_unknown=resp.status_code == 408 or 500 <= resp.status_code < 600,
        request_id=request_id or None,
        client_request_id=client_request_id,
    )


def _retry_delay(attempt: int) -> float:
    base = settings.openai_retry_base_s
    cap = settings.openai_retry_max_s
    raw = min(cap, base * (2 ** max(0, attempt - 1)))
    return random.uniform(0, raw) if raw > 0 else 0.0


def _rehearsal_image(label: str) -> ImageResult | None:
    """Período de testes: imagem local, sem nenhuma chamada à OpenAI."""
    if not settings.skip_openai:
        return None
    from app.workers.handlers.common import _offline_png

    return ImageResult(
        image_bytes=_offline_png(
            (label or "Imagem genérica")[:80],
            palette=((235, 243, 250), (255, 250, 242)),
        ),
        cost_usd=0,
        meta={"provider": "demo", "rehearsal": True},
    )


def _retry_after_s(resp: httpx.Response) -> float | None:
    raw = resp.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        value = float(str(raw).strip())
    except ValueError:
        return None
    if value <= 0:
        return None
    return min(value, settings.openai_retry_max_s)


def _parse_b64_response(data: dict) -> tuple[bytes, str, dict]:
    items = data.get("data") or []
    if not items:
        raise ProviderError("OpenAI: resposta sem imagem", transient=False)
    first = items[0]
    b64 = first.get("b64_json")
    if not b64:
        raise ProviderError("OpenAI: data[0] sem b64_json", transient=False)
    mime = "image/png"
    out_fmt = (data.get("output_format") or first.get("output_format") or "png").lower()
    if out_fmt == "jpeg":
        mime = "image/jpeg"
    elif out_fmt == "webp":
        mime = "image/webp"
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return base64.b64decode(b64), mime, usage


class OpenAIImageProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        timeout: float | None = None,
        model: str | None = None,
    ):
        self._api_key = api_key or settings.openai_api_key
        self._timeout = timeout if timeout is not None else settings.openai_timeout_s
        self._model = model or settings.openai_image_model

    def _image_options(self, *, edit: bool = False) -> dict[str, str]:
        options = {"quality": settings.openai_image_quality}
        if self._model in {"gpt-image-2.6-sunburst", "gpt-image-2.6-flare"}:
            options["complexity"] = "high"
        if edit and self._model in {"gpt-image-1", "gpt-image-1.5"}:
            options["input_fidelity"] = "high"
        return options

    def _headers(self, client_request_id: str) -> dict[str, str]:
        if not self._api_key:
            raise ProviderError("OPENAI_API_KEY ausente", transient=False)
        return {
            "Authorization": f"Bearer {self._api_key}",
            "X-Client-Request-Id": client_request_id,
        }

    @track(name="openai_generate", type="llm", capture_input=False, capture_output=False)
    async def _generate_text(self, prompt: str, *, size: str, aspect_hint: str = "") -> ImageResult:
        body = {
            "model": self._model,
            "prompt": prompt,
            "size": size,
            **self._image_options(),
        }
        update_span(metadata={"provider": "openai", "model": self._model, "mode": "generate"})
        return await self._post_json("/images/generations", body)

    async def _generate_with_refs(
        self, prompt: str, images: list[bytes], *, size: str
    ) -> ImageResult:
        refs = [img for img in images if img]
        if not refs:
            return await self._generate_text(prompt, size=size)
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        for idx, img in enumerate(refs):
            ext, mime = "png", "image/png"
            if img.startswith(b"\xff\xd8\xff"):
                ext, mime = "jpg", "image/jpeg"
            elif img.startswith(b"RIFF") and img[8:12] == b"WEBP":
                ext, mime = "webp", "image/webp"
            files.append(("image[]" if len(refs) > 1 else "image", (f"ref{idx}.{ext}", img, mime)))
        data = {
            "model": self._model,
            "prompt": prompt,
            "size": size,
            **self._image_options(edit=True),
        }
        update_span(
            metadata={
                "provider": "openai",
                "model": self._model,
                "mode": "edit",
                "ref_count": len(refs),
            }
        )
        return await self._post_multipart("/images/edits", data=data, files=files)

    @journaled("openai:image_json")
    async def _post_json(self, path: str, body: dict) -> ImageResult:
        rehearsal = _rehearsal_image(str(body.get("prompt") or "Imagem genérica"))
        if rehearsal is not None:
            return rehearsal
        url = f"{_OPENAI_BASE}{path}"
        last_error: ProviderError | None = None
        attempts = max(1, int(settings.openai_max_retries))

        for attempt in range(1, attempts + 1):
            client_request_id = reserve_request_id()
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(
                        url, headers=self._headers(client_request_id), json=body
                    )
            except httpx.RequestError as exc:
                retry_safe = isinstance(
                    exc, (httpx.ConnectTimeout, httpx.ConnectError, httpx.PoolTimeout)
                )
                last_error = ProviderError(
                    str(exc),
                    transient=True,
                    retry_safe=retry_safe,
                    outcome_unknown=not retry_safe,
                    client_request_id=client_request_id,
                )
                if not retry_safe or attempt >= attempts:
                    raise last_error
                await asyncio.sleep(_retry_delay(attempt))
                continue

            if resp.status_code >= 400:
                last_error = _error_from_response(resp, client_request_id=client_request_id)
                if not last_error.transient or not last_error.retry_safe or attempt >= attempts:
                    raise last_error
                delay = _retry_after_s(resp) or _retry_delay(attempt)
                logger.warning(
                    "OpenAI %s (tentativa %s/%s); retry em %.1fs",
                    resp.status_code,
                    attempt,
                    attempts,
                    delay,
                )
                await asyncio.sleep(delay)
                continue

            request_id = str(resp.headers.get("x-request-id") or "").strip() or None
            try:
                data = resp.json()
                image_bytes, mime, usage = _parse_b64_response(data)
            except ProviderError as exc:
                raise ProviderError(
                    str(exc),
                    transient=False,
                    retry_safe=False,
                    outcome_unknown=True,
                    request_id=request_id,
                    client_request_id=client_request_id,
                ) from exc
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                raise ProviderError(
                    "OpenAI respondeu sem uma imagem utilizável",
                    transient=False,
                    outcome_unknown=True,
                    request_id=request_id,
                    client_request_id=client_request_id,
                ) from exc
            cost = openai_image_cost(usage if usage else None, self._model)
            update_span(
                output={"ok": True, "mime": mime, "attempts": attempt},
                metadata={"cost_usd": cost, "usage": usage, "attempts": attempt},
            )
            return ImageResult(
                image_bytes=image_bytes,
                mime_type=mime,
                cost_usd=cost,
                meta={
                    "provider": "openai",
                    "model": self._model,
                    "attempts": attempt,
                    "usage": usage,
                    "request_id": request_id,
                    "client_request_id": client_request_id,
                },
            )

        assert last_error is not None
        raise last_error

    @journaled("openai:image_edit")
    async def _post_multipart(
        self,
        path: str,
        *,
        data: dict,
        files: list[tuple[str, tuple[str, bytes, str]]],
    ) -> ImageResult:
        rehearsal = _rehearsal_image(str(data.get("prompt") or "Imagem genérica"))
        if rehearsal is not None:
            return rehearsal
        url = f"{_OPENAI_BASE}{path}"
        last_error: ProviderError | None = None
        attempts = max(1, int(settings.openai_max_retries))

        for attempt in range(1, attempts + 1):
            client_request_id = reserve_request_id()
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(
                        url,
                        headers=self._headers(client_request_id),
                        data=data,
                        files=files,
                    )
            except httpx.RequestError as exc:
                retry_safe = isinstance(
                    exc, (httpx.ConnectTimeout, httpx.ConnectError, httpx.PoolTimeout)
                )
                last_error = ProviderError(
                    str(exc),
                    transient=True,
                    retry_safe=retry_safe,
                    outcome_unknown=not retry_safe,
                    client_request_id=client_request_id,
                )
                if not retry_safe or attempt >= attempts:
                    raise last_error
                await asyncio.sleep(_retry_delay(attempt))
                continue

            if resp.status_code >= 400:
                last_error = _error_from_response(resp, client_request_id=client_request_id)
                if not last_error.transient or not last_error.retry_safe or attempt >= attempts:
                    raise last_error
                delay = _retry_after_s(resp) or _retry_delay(attempt)
                logger.warning(
                    "OpenAI %s (tentativa %s/%s); retry em %.1fs",
                    resp.status_code,
                    attempt,
                    attempts,
                    delay,
                )
                await asyncio.sleep(delay)
                continue

            request_id = str(resp.headers.get("x-request-id") or "").strip() or None
            try:
                payload = resp.json()
                image_bytes, mime, usage = _parse_b64_response(payload)
            except ProviderError as exc:
                raise ProviderError(
                    str(exc),
                    transient=False,
                    retry_safe=False,
                    outcome_unknown=True,
                    request_id=request_id,
                    client_request_id=client_request_id,
                ) from exc
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                raise ProviderError(
                    "OpenAI respondeu sem uma imagem utilizável",
                    transient=False,
                    outcome_unknown=True,
                    request_id=request_id,
                    client_request_id=client_request_id,
                ) from exc
            cost = openai_image_cost(usage if usage else None, self._model)
            return ImageResult(
                image_bytes=image_bytes,
                mime_type=mime,
                cost_usd=cost,
                meta={
                    "provider": "openai",
                    "model": self._model,
                    "attempts": attempt,
                    "usage": usage,
                    "request_id": request_id,
                    "client_request_id": client_request_id,
                },
            )

        assert last_error is not None
        raise last_error

    async def generate_character(
        self, *, prompt: str, reference_images: list[bytes], style: str
    ) -> ImageResult:
        refs = [img for img in (reference_images or []) if img]
        if cartoon_style.applies(style) and prompt == AVATAR_PROMPT:
            prompt = (
                "Crie o personagem-base reconhecivel a partir das fotos originais, "
                "meio corpo, fundo creme, sem texto. Preserve idade e identidade. "
                + cartoon_style.DIRECTION
            )
        text = (
            f"Estilo pedido: '{style}'. {prompt}"
            if refs
            else f"Gere a partir do texto. Nao ha foto anexa. Estilo pedido: '{style}'. {prompt}"
        )
        text, refs = cartoon_style.inputs(text, refs, style)
        return await self._generate_with_refs(text, refs, size=settings.openai_image_size_portrait)

    async def generate_scene(
        self,
        *,
        prompt: str,
        character_ref: bytes,
        style: str,
        photo: bytes | None = None,
        extra_refs: list[bytes] | None = None,
        reference_role: str = "character",
        landscape: bool = False,
    ) -> ImageResult:
        extras = [img for img in (extra_refs or []) if img]
        size = "1536x1024" if landscape else settings.openai_image_size_square
        if photo:
            # Original photographs always outrank any generated avatar or cover.
            from app.services.book_profile import IDENTITY

            role = "CAPA aprovada" if reference_role == "cover" else "avatar ou continuidade visual"
            secondary = [character_ref] if character_ref and character_ref != photo else []
            reference_note = f"SEGUNDA imagem: {role}. " if secondary else ""
            text = (
                f"PRIMEIRA imagem: FOTO ORIGINAL, fonte definitiva da identidade. "
                f"{reference_note}Referencias seguintes: fotos adicionais e "
                f"continuidade, conforme a ficha. {IDENTITY}\nEstilo: {style}.\n{prompt}"
            )
            text, images = cartoon_style.inputs(text, [photo] + secondary + extras, style)
            return await self._generate_with_refs(text, images, size=size)
        if reference_role == "cover":
            # Preserve the product prompt: this reference is a book cover,
            # never an avatar or an instruction to illustrate the real person.
            text = f"{prompt}\nEstilo da fotografia: {style}."
            text, images = cartoon_style.inputs(text, [character_ref] + extras, style)
            return await self._generate_with_refs(text, images, size=size)
        identity = (
            "A primeira imagem e o AVATAR (unica fonte de verdade do rosto, "
            "cabelo, idade e proporcoes). NAO copie a roupa dele. "
        )
        if extras:
            identity += "As imagens seguintes sao referencias de figurino, ficha ou estilo. "
        prefix = cartoon_style.DIRECTION if cartoon_style.applies(style) else SCENE_GEN_PREFIX
        text = (
            f"{prefix}{identity}"
            f"Ilustre no estilo '{style}', identico ao estilo da referencia. "
            f"Cena: {prompt}"
        )
        images = [character_ref] + extras
        text, images = cartoon_style.inputs(text, images, style)
        return await self._generate_with_refs(text, images, size=size)

    async def expand_scene(self, *, canvas: bytes, mask: bytes, prompt: str) -> ImageResult:
        """Fill the transparent surroundings of already purchased, scaled artwork."""
        data = {
            "model": self._model,
            "prompt": prompt,
            "size": "1024x1024",
            **self._image_options(edit=True),
        }
        return await self._post_multipart(
            "/images/edits",
            data=data,
            files=[
                ("image", ("scene.png", canvas, "image/png")),
                ("mask", ("mask.png", mask, "image/png")),
            ],
        )

    async def generate_realistic(
        self, *, photo: bytes, prompt: str, negative: str = "", style: str = "realistic"
    ) -> ImageResult:
        text = prompt
        if negative:
            text += f"\n\nNegative prompt (evite/avoid): {negative}"
        text += f"\nEstilo: {style}"
        text, images = cartoon_style.inputs(text, [photo], style)
        return await self._generate_with_refs(
            text, images, size=settings.openai_image_size_portrait
        )

    async def refine_identity(
        self, *, photo: bytes, illustration: bytes, style: str = "realistic"
    ) -> ImageResult:
        """Corrige o rosto da ilustracao para ficar fiel a foto.

        Ordem: (1) foto/recorte = verdade; (2) personagem a corrigir.
        """
        if not photo or not illustration:
            raise ProviderError("refine_identity OpenAI exige foto e ilustracao", transient=False)
        prompt = REFINE_IDENTITY_AVATAR_PROMPT if "CGI" in (style or "") else REFINE_IDENTITY_PROMPT
        if cartoon_style.applies(style):
            prompt = (
                "Corrija somente a identidade do personagem da SEGUNDA imagem usando a "
                "PRIMEIRA foto original. Preserve idade, tracos, pose, roupas, expressao, "
                "cenario e acabamento Cartoon; nao transforme o rosto em fotografia. "
            )
        prompt, images = cartoon_style.inputs(prompt, [photo, illustration], style)
        return await self._generate_with_refs(
            prompt,
            images,
            size=settings.openai_image_size_portrait,
        )

    async def refine_scene(
        self,
        *,
        character_ref: bytes,
        scene: bytes,
        style: str = "realistic",
        photo: bytes | None = None,
    ) -> ImageResult:
        """Corrige a cabeca na cena usando o avatar (nao a foto crua).

        Ordem: (1) avatar; (2) cena. `photo` e ignorado de proposito.
        """
        if not character_ref or not scene:
            raise ProviderError("refine_scene OpenAI exige avatar e cena", transient=False)
        if cartoon_style.applies(style):
            images = [photo, character_ref, scene] if photo else [character_ref, scene]
            scene_number = 3 if photo else 2
            prompt = (
                f"Corrija somente a identidade na imagem {scene_number} (cena). "
                "A primeira imagem define a identidade; preserve acabamento Cartoon, "
                "idade, figurino, pose, expressao, enquadramento, texto e cenario da cena. "
            )
            prompt, images = cartoon_style.inputs(prompt, images, style)
            return await self._generate_with_refs(
                prompt, images, size=settings.openai_image_size_square
            )
        if photo:
            from app.services.book_profile import IDENTITY

            return await self._generate_with_refs(
                f"{IDENTITY} Corrija somente a identidade na TERCEIRA imagem (cena); "
                "PRIMEIRA = foto original, SEGUNDA = avatar de continuidade. Preserve "
                f"figurino, pose, expressao, enquadramento e cenario. Estilo: {style}.",
                [photo, character_ref, scene],
                size=settings.openai_image_size_square,
            )
        return await self._generate_with_refs(
            REFINE_SCENE_PROMPT,
            [character_ref, scene],
            size=settings.openai_image_size_square,
        )
