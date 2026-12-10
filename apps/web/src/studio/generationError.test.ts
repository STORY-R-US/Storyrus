import { describe, expect, it } from "vitest";
import { generationError, internalGenerationIssue, serviceUnavailable } from "./generationError";
import { studioCopy } from "./i18n";

describe.each(["pt", "en", "es"] as const)("book failures in %s", (lang) => {
  const copy = studioCopy(lang);
  it("explains internal failures in the selected language", () => {
    const message = generationError(copy, "BOOK_GENERATED_CONTENT_INVALID");
    expect(message).toContain({ pt: "Uma etapa interna", en: "An internal creation step", es: "una etapa interna" }[lang]);
  });
  it.each([
    ["BOOK_LAYOUT_UNSAFE", "previewNoSafeTextArea"],
    ["BOOK_GENERATED_CONTENT_INVALID", "previewInternalCreationFailed"],
    ["BOOK_STORAGE_TEMPORARY", "previewInternalCreationFailed"],
    ["BOOK_TEXT_INVALID", "previewBookTextInvalid"],
    ["Os versos gerados precisam ser mais curtos para manter a leitura confortável", "previewBookTextInvalid"],
    ["BOOK_REVIEW_INVALID", "previewBookReviewInvalid"],
    ["BOOK_ART_REJECTED", "previewBookArtRejected"],
    ["BOOK_ART_UNAVAILABLE", "previewBookArtUnavailable"],
    ["BOOK_ART_INVALID", "previewBookArtUnavailable"],
  ] as const)("explains %s without exposing provider prose", (code, key) => {
    expect(generationError(copy, `Etapa editorial cover:art: ${code}: internal detail`)).toBe(copy[key]);
  });
  it("keeps an uncertain paid result blocked ahead of other classifications", () => {
    expect(generationError(copy, "GENERATION_OUTCOME_UNKNOWN BOOK_LAYOUT_UNSAFE")).toBe(copy.previewGenerationOutcomeUnknown);
  });
});


it.each(["BOOK_ART_REJECTED", "BOOK_LAYOUT_UNSAFE", "GENERATION_OUTCOME_UNKNOWN", "500: Erro interno", "ValueError: internal detail", "INPUT_SAFETY_CHECK_UNAVAILABLE", "INPUT_SAFETY_CHECK_INVALID"])("routes %s to internal review", (message) => {
  expect(internalGenerationIssue(message)).toBe(true);
});
it.each(["INPUT_SAFETY_BLOCKED", "INPUT_SAFETY_CHECK_INVALID_IMAGE", "Confirme a autorização das fotos"])("keeps necessary customer decisions actionable: %s", (message) => {
  expect(internalGenerationIssue(message)).toBe(false);
});


describe("sem crédito na IA (09/12)", () => {
  const t = studioCopy("pt");

  it("troca o erro técnico pelo aviso de serviço indisponível", () => {
    const error = 'AI_CREDITS_EXHAUSTED: OpenAI 429: {"code":"insufficient_quota"}';
    expect(serviceUnavailable(error)).toBe(true);
    expect(generationError(t, error)).toMatch(/temporariamente indisponível\. Volte mais tarde/);
    expect(internalGenerationIssue(error)).toBe(false);
  });

  it("vale também para o teto de gasto do dia e para conta sem créditos", () => {
    expect(generationError(t, "402: Teto diario de USD atingido (5.0 >= 5.0)")).toBe(t.serviceUnavailable);
    expect(generationError(t, "402: Creditos insuficientes: requer 3, disponivel 0")).toBe(t.serviceUnavailable);
  });

  it("não muda os outros erros", () => {
    expect(serviceUnavailable("OpenAI 500: erro")).toBe(false);
    expect(internalGenerationIssue("OpenAI 500: erro")).toBe(true);
  });
});
