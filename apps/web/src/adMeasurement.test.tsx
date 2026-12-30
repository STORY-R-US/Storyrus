import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import {
  AD_CONSENT_KEY,
  readAdConsent,
  reportPendingPurchase,
  resetAdMeasurementForTests,
  setAdConsent,
  trackCheckoutStarted,
  trackPaidOrder,
  trackPreviewRequested,
} from "./adMeasurement";
import { AdConsent, AdConsentReview } from "./AdConsent";
import { api } from "./api";
import * as connection from "./backendConnection";
import { PrintCheckout } from "./studio/PrintCheckout";
import { writeStoredLang } from "./i18n/lang";
import { legalDocument } from "./legalCopy";
import type { PrintOrder } from "./types";

const PIXEL = "123456789012345";
const order = { id: "o1", project_id: "p1", currency: "BRL", amount_cents: 25900, payment_status: "pending" } as PrintOrder;

const scripts = () => document.querySelectorAll('script[src*="connect.facebook.net"]');
/** Chamadas que ficaram na fila do Pixel (o script de verdade nunca carrega no teste). */
const calls = () => (window.fbq?.queue ?? []).map((args) => Array.from(args));
const events = () => calls().filter(([kind]) => kind === "track").map(([, name]) => name);

function show(path = "/") {
  return render(<MemoryRouter initialEntries={[path]}><AdConsent /></MemoryRouter>);
}

beforeEach(() => {
  localStorage.setItem("lang", "pt");
  vi.stubEnv("VITE_META_PIXEL_ID", PIXEL);
});
afterEach(() => {
  resetAdMeasurementForTests();
  localStorage.clear();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("Medição de anúncios desligada", () => {
  it.each(["", "abc", "<script>"])("sem um ID válido (%j) não mostra aviso nem carrega nada", (id) => {
    vi.stubEnv("VITE_META_PIXEL_ID", id);
    localStorage.setItem(AD_CONSENT_KEY, "granted");
    show();
    trackPreviewRequested("p1");
    trackCheckoutStarted("p1", order);
    expect(screen.queryByTestId("ad-consent")).not.toBeInTheDocument();
    expect(scripts()).toHaveLength(0);
    expect(window.fbq).toBeUndefined();
    expect(localStorage.length).toBe(2);
  });
});

describe("Aviso de cookies", () => {
  it("não carrega o Pixel antes da escolha", () => {
    show();
    trackPreviewRequested("p1");
    expect(screen.getByTestId("ad-consent")).toBeInTheDocument();
    expect(scripts()).toHaveLength(0);
    expect(window.fbq).toBeUndefined();
  });

  it("recusar fecha o aviso, guarda a escolha e continua sem Pixel", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: "Recusar" }));
    expect(screen.queryByTestId("ad-consent")).not.toBeInTheDocument();
    expect(readAdConsent()).toBe("denied");
    trackPreviewRequested("p1");
    expect(scripts()).toHaveLength(0);
  });

  it("aceitar carrega o Pixel uma vez, sem coleta automática, e registra a página", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: "Aceitar" }));
    expect(scripts()).toHaveLength(1);
    expect(calls()).toContainEqual(["set", "autoConfig", false, PIXEL]);
    // Sem dados do cliente no init: nada de e-mail, telefone ou nome.
    expect(calls()).toContainEqual(["init", PIXEL]);
    expect(window.fbq?.disablePushState).toBe(true);
    expect(events()).toEqual(["PageView"]);
  });

  it("espera o aviso de conexão sair, porque os dois ficam no mesmo lugar", () => {
    vi.spyOn(connection, "isBackendWarming").mockReturnValue(true);
    show();
    expect(screen.queryByTestId("ad-consent")).not.toBeInTheDocument();
  });

  it("aceitar e recusar têm o mesmo destaque", () => {
    show();
    const accept = screen.getByRole("button", { name: "Aceitar" });
    const refuse = screen.getByRole("button", { name: "Recusar" });
    expect(accept.className).toBe(refuse.className);
  });

  it.each([["en", "Accept", "Decline"], ["es", "Aceptar", "Rechazar"]])("fala %s", (lang, accept, refuse) => {
    localStorage.setItem("lang", lang);
    show();
    expect(screen.getByRole("button", { name: accept })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: refuse })).toBeInTheDocument();
  });

  it("acompanha a troca de idioma sem mexer no idioma da página", () => {
    document.documentElement.lang = "en";
    show("/privacy");
    act(() => writeStoredLang("es"));
    expect(screen.getByRole("button", { name: "Aceptar" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
  });

  it.each(["/pedidos", "/gastos", "/usuarios"])("não aparece no painel interno %s", (path) => {
    setAdConsent("granted");
    show(path);
    expect(events()).not.toContain("PageView");
    localStorage.removeItem(AD_CONSENT_KEY);
    resetAdMeasurementForTests();
    show(path);
    expect(screen.queryByTestId("ad-consent")).not.toBeInTheDocument();
  });

  it.each(["/app", "/conta", "/meus-pedidos", "/entrar"])("não registra visita na área da conta %s", (path) => {
    setAdConsent("granted");
    show(path);
    expect(events()).not.toContain("PageView");
  });

  it("a escolha pode ser revista na política de privacidade", async () => {
    setAdConsent("granted");
    trackPreviewRequested("p0");
    document.cookie = "_fbp=fb.1.1.1";
    render(<AdConsentReview />);
    await userEvent.click(screen.getByRole("button", { name: "Não Permitir Medição de Anúncios" }));
    expect(readAdConsent()).toBe("denied");
    expect(calls()).toContainEqual(["consent", "revoke"]);
    expect(document.cookie).not.toContain("_fbp");
    trackPreviewRequested("p1");
    expect(events()).toEqual(["Lead"]);
  });
});

describe("Prévia, pagamento e compra", () => {
  it("conta cada prévia uma vez e sem dados da criança", () => {
    setAdConsent("granted");
    trackPreviewRequested("p1");
    trackPreviewRequested("p1");
    trackPreviewRequested("p2");
    const leads = calls().filter(([, name]) => name === "Lead");
    expect(leads).toEqual([
      ["track", "Lead", { content_category: "previa" }, { eventID: "previa-p1" }],
      ["track", "Lead", { content_category: "previa" }, { eventID: "previa-p2" }],
    ]);
  });

  it("início do pagamento leva só valor e moeda", () => {
    setAdConsent("granted");
    trackCheckoutStarted("p1", order);
    expect(calls()).toContainEqual(["track", "InitiateCheckout", { value: 259, currency: "BRL" }, { eventID: "pagamento-o1" }]);
  });

  it("o botão de pagar registra o início do pagamento antes de sair do site", async () => {
    setAdConsent("granted");
    const ready = { ...order, code: "SR-1", country: "BR", payment_status: "unpaid", quantity: 1, status: "awaiting_payment",
      cover_type: "soft", book_size: "M", book_price_cents: 22900, items_price_cents: 22900, freight_options: [],
      freight_price_cents: null, tracking_code: null, checkout_available: true, checkout_url: null,
      prices: { extra: { ebook: 2900, video: 10900, bundle: 11900 }, digital: { ebook: 17700, video: 28900, bundle: 29900 } },
      recipient_name: "Ana", postal_code: "01310100", street: "Av Paulista", number: "1000", complement: "",
      district: "Bela Vista", city: "São Paulo", state: "SP" } as unknown as PrintOrder;
    vi.spyOn(api, "printOrder").mockResolvedValue(ready);
    vi.spyOn(api, "checkoutPrint").mockResolvedValue({ ...ready, payment_status: "pending", amount_cents: 22900, checkout_url: "#pagar" });
    render(<PrintCheckout projectId="p1" />);
    await userEvent.click(await screen.findByRole("button", { name: /pagamento|pagar/i }));
    await vi.waitFor(() => expect(window.location.hash).toBe("#pagar"));
    window.location.hash = "";
    expect(calls()).toContainEqual(["track", "InitiateCheckout", { value: 229, currency: "BRL" }, { eventID: "pagamento-o1" }]);
  });

  it("no Chile o valor é em pesos inteiros", () => {
    setAdConsent("granted");
    trackCheckoutStarted("p1", { ...order, currency: "CLP", amount_cents: 95990 });
    expect(calls()).toContainEqual(["track", "InitiateCheckout", { value: 95990, currency: "CLP" }, { eventID: "pagamento-o1" }]);
  });

  it("a compra só conta depois do pagamento confirmado, e uma vez", async () => {
    setAdConsent("granted");
    trackCheckoutStarted("p1", order);
    const read = vi.spyOn(api, "printOrder").mockResolvedValueOnce(order).mockResolvedValue({ ...order, payment_status: "paid" });
    await reportPendingPurchase();
    expect(events()).not.toContain("Purchase");
    await reportPendingPurchase();
    await reportPendingPurchase();
    expect(calls().filter(([, name]) => name === "Purchase")).toEqual([
      ["track", "Purchase", { value: 259, currency: "BRL" }, { eventID: "compra-o1" }],
    ]);
    expect(read).toHaveBeenCalledTimes(2);
  });

  it("pagamento confirmado sem início neste navegador não vira compra", () => {
    setAdConsent("granted");
    trackPaidOrder({ ...order, payment_status: "paid" });
    expect(events()).not.toContain("Purchase");
  });

  it("pagamento iniciado há mais de 7 dias não é mais procurado", async () => {
    setAdConsent("granted");
    trackCheckoutStarted("p1", order);
    const read = vi.spyOn(api, "printOrder");
    vi.spyOn(Date, "now").mockReturnValue(new Date().getTime() + 8 * 24 * 60 * 60 * 1000);
    await reportPendingPurchase();
    expect(read).not.toHaveBeenCalled();
  });

  it("falha ao consultar o pedido não quebra a página", async () => {
    setAdConsent("granted");
    trackCheckoutStarted("p1", order);
    vi.spyOn(api, "printOrder").mockRejectedValue(new Error("500: fora do ar"));
    await expect(reportPendingPurchase()).resolves.toBeUndefined();
  });
});

describe("Política de privacidade", () => {
  it.each(["pt", "en", "es"] as const)("explica os anúncios e não promete mais que não há publicidade segmentada (%s)", (lang) => {
    const text = JSON.stringify(legalDocument(lang, "privacy"));
    expect(text).not.toMatch(/não fazemos publicidade segmentada|run targeted advertising|no hacemos publicidad segmentada/);
    expect(text).toMatch(/Anúncios e Medição|Advertising and Measurement|Anuncios y Medición/);
    expect(text).toMatch(/Pixel da Meta|Meta Pixel|Píxel de Meta/);
    expect(text).toMatch(/Não vendemos dados pessoais|We do not sell personal information|No vendemos datos personales/);
  });
});
