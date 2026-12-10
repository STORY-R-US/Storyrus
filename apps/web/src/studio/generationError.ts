import type { Job } from "../types";
import type { StudioCopy } from "./i18n";

export function uncertainGeneration(message?: string | null, job?: Job | null): boolean {
  return /GENERATION_OUTCOME_UNKNOWN/i.test(message || "") ||
    job?.result?.last_provider_error?.outcome_unknown === true;
}

/**
 * Sem crédito na IA (OpenAI), teto de gasto do dia ou conta sem créditos (09/12/2026,
 * pedido do André): o cliente vê "serviço temporariamente indisponível", não o erro técnico.
 */
const SERVICE_UNAVAILABLE = /AI_CREDITS_EXHAUSTED|insufficient_quota|billing_hard_limit|billing_not_active|exceeded your current quota|credit_balance_exhausted|no credits remaining|Teto di[aá]rio|Cr[eé]ditos insuficientes|^(?:402|503):/i;

export function serviceUnavailable(message?: string | null): boolean {
  return SERVICE_UNAVAILABLE.test(message || "");
}

export function generationError(t: StudioCopy, message?: string | null, job?: Job | null) {
  if (serviceUnavailable(message)) return t.serviceUnavailable;
  if (uncertainGeneration(message, job)) {
    const requestId = job?.result?.last_provider_error?.client_request_id ||
      job?.result?.last_provider_error?.request_id;
    return `${t.previewGenerationOutcomeUnknown}${requestId ? ` ${t.previewRequestId}: ${requestId}` : ""}`;
  }
  if (/BOOK_GENERATED_CONTENT_INVALID|BOOK_STORAGE_TEMPORARY/.test(message || "")) return t.previewInternalCreationFailed;
  if (/BOOK_LAYOUT_UNSAFE/.test(message || "")) return t.previewNoSafeTextArea;
  if (/BOOK_TEXT_INVALID|Os versos gerados precisam ser mais curtos|Cada verso gerado precisa ter de 2 a 4 linhas/.test(message || "")) return t.previewBookTextInvalid;
  if (/BOOK_REVIEW_INVALID/.test(message || "")) return t.previewBookReviewInvalid;
  if (/BOOK_ART_(?:UNAVAILABLE|INVALID)|Arte original armazenada|Arte editorial armazenada|Arquivo da capa alterado/.test(message || "")) return t.previewBookArtUnavailable;
  if (/BOOK_ART_REJECTED|Capa ou ilustração reprovada/.test(message || "")) return t.previewBookArtRejected;
  if (/INPUT_SAFETY_BLOCKED/i.test(message || "")) return t.previewInputSafetyBlocked;
  if (/moderation_block|content_policy_violation/i.test(message || "")) return t.previewProviderSafetyBlocked;
  if (/INPUT_SAFETY_CHECK_INVALID_IMAGE/i.test(message || "")) return t.previewInvalidPhoto;
  if (/INPUT_SAFETY_CHECK_(?:UNAVAILABLE|INVALID)/i.test(message || "")) return t.previewSafetyCheckUnavailable;
  if (/OpenAI \d{3}:|image_generation_user_error/i.test(message || "")) return t.previewProviderFailed;
  return message;
}


/** Internal failures belong to operations, not to customer text/photo correction. */
export function internalGenerationIssue(message?: string | null, job?: Job | null): boolean {
  if (serviceUnavailable(message)) return false;
  return uncertainGeneration(message, job) || /BOOK_(?:ART_|LAYOUT_UNSAFE|TEXT_INVALID|REVIEW_INVALID|GENERATED_CONTENT_INVALID|STORAGE_TEMPORARY)|INPUT_SAFETY_CHECK_(?:UNAVAILABLE|INVALID(?!_IMAGE))|Os versos gerados precisam|Cada verso gerado precisa|Capa ou ilustração reprovada|OpenAI (?:429|5\d\d):|^5\d\d:|(?:ValueError|RuntimeError|AssertionError|ProviderError):|Perfil editorial alterado/i.test(message || "");
}
