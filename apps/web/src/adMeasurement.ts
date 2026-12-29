/**
 * Medição dos anúncios pelo Pixel da Meta.
 *
 * Desligada até existir VITE_META_PIXEL_ID na Vercel: sem ele não há aviso, script nem cookie.
 * Com o ID, nada carrega antes de o visitante aceitar. Só saem as quatro ações abaixo, sem nome,
 * foto, idade, história, e-mail, telefone ou endereço.
 */
import { api } from "./api";
import type { PrintOrder } from "./types";

type Fbq = {
  (...args: unknown[]): void;
  callMethod?: (...args: unknown[]) => void;
  queue: unknown[][];
  push?: Fbq;
  loaded?: boolean;
  version?: string;
  disablePushState?: boolean;
};

declare global {
  interface Window {
    fbq?: Fbq;
    _fbq?: Fbq;
  }
}

export type AdConsentChoice = "granted" | "denied";

export const AD_CONSENT_KEY = "storyrus.adConsent";
const PENDING_KEY = "storyrus.adCheckout";
const PENDING_DAYS = 7;
const DAY = 24 * 60 * 60 * 1000;

/** Só as páginas abertas a todos contam visita. Conta, Estúdio, painéis e links com token ficam fora. */
const PUBLIC_PAGE = /^\/(?:$|cartoon$|landing$|exemplos$|catalogo(?:\/|$)|livro\/)/;

const listeners = new Set<() => void>();
const sentPreviews = new Set<string>();

function pixelId(): string {
  const id = String(import.meta.env.VITE_META_PIXEL_ID ?? "").trim();
  return /^\d{10,20}$/.test(id) ? id : "";
}

export const adMeasurementEnabled = () => pixelId() !== "";
export const isPublicPage = (path: string) => PUBLIC_PAGE.test(path);

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* navegador sem armazenamento: o aviso volta na próxima visita */
  }
}

export function readAdConsent(): AdConsentChoice | null {
  const value = read(AD_CONSENT_KEY);
  return value === "granted" || value === "denied" ? value : null;
}

export function subscribeAdConsent(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function clearPixelCookies() {
  const host = window.location.hostname;
  const domains = ["", `; domain=${host}`, `; domain=.${host.split(".").slice(-2).join(".")}`];
  for (const name of ["_fbp", "_fbc"])
    for (const domain of domains) document.cookie = `${name}=; Max-Age=0; path=/${domain}`;
}

export function setAdConsent(choice: AdConsentChoice) {
  write(AD_CONSENT_KEY, choice);
  if (choice === "denied") {
    window.fbq?.("consent", "revoke");
    clearPixelCookies();
    write(PENDING_KEY, null);
  } else {
    window.fbq?.("consent", "grant");
  }
  listeners.forEach((listener) => listener());
}

const allowed = () => adMeasurementEnabled() && readAdConsent() === "granted";

function loadPixel(): Fbq {
  if (window.fbq) return window.fbq;
  const fbq: Fbq = Object.assign(
    (...args: unknown[]) => {
      if (fbq.callMethod) fbq.callMethod(...args);
      else fbq.queue.push(args);
    },
    { queue: [] as unknown[][], loaded: true, version: "2.0", disablePushState: true },
  );
  fbq.push = fbq;
  window.fbq = fbq;
  window._fbq ??= fbq;
  const script = document.createElement("script");
  script.async = true;
  script.src = "https://connect.facebook.net/en_US/fbevents.js";
  document.head.appendChild(script);
  const id = pixelId();
  // Sem isto o Pixel lê sozinho os botões e os textos da página, que têm o nome da criança.
  fbq("set", "autoConfig", false, id);
  fbq("init", id);
  return fbq;
}

function track(event: string, data?: Record<string, unknown>, eventID?: string) {
  if (!allowed()) return false;
  const args: unknown[] = ["track", event];
  if (data) args.push(data);
  if (eventID) args.push({ eventID });
  loadPixel()(...args);
  return true;
}

/** Deixa o Pixel carregado nas telas da prévia e do pagamento, que saem do site logo após o clique. */
export function prepareAdMeasurement() {
  if (allowed()) loadPixel();
}

export function trackPageView() {
  track("PageView");
}

/** A família pediu a prévia. Conta uma vez por livro. */
export function trackPreviewRequested(projectId: string) {
  if (sentPreviews.has(projectId)) return;
  if (track("Lead", { content_category: "previa" }, `previa-${projectId}`)) sentPreviews.add(projectId);
}

function orderValue(order: PrintOrder) {
  const currency = order.currency || "BRL";
  const amount = order.amount_cents ?? 0;
  // O peso chileno não tem centavos: o servidor já manda o valor inteiro.
  return { value: currency === "CLP" ? amount : amount / 100, currency };
}

type Pending = { projectId: string; orderId: string; at: number };

function readPending(): Pending | null {
  try {
    const pending = JSON.parse(read(PENDING_KEY) || "null") as Pending | null;
    if (!pending?.projectId || !pending.orderId) return null;
    if (Date.now() - pending.at <= PENDING_DAYS * DAY) return pending;
  } catch {
    /* valor inválido: descarta abaixo */
  }
  write(PENDING_KEY, null);
  return null;
}

/** A família foi para a tela de pagamento. Guarda o pedido para reconhecer a compra na volta. */
export function trackCheckoutStarted(projectId: string, order: PrintOrder) {
  if (!track("InitiateCheckout", orderValue(order), `pagamento-${order.id}`)) return;
  write(PENDING_KEY, JSON.stringify({ projectId, orderId: order.id, at: Date.now() } satisfies Pending));
}

/** Compra: só com pagamento confirmado pelo servidor e iniciado neste navegador. */
export function trackPaidOrder(order: PrintOrder) {
  if (order.payment_status !== "paid" || !allowed() || readPending()?.orderId !== order.id) return;
  track("Purchase", orderValue(order), `compra-${order.id}`);
  write(PENDING_KEY, null);
}

export async function reportPendingPurchase() {
  if (!allowed()) return;
  const pending = readPending();
  if (!pending) return;
  try {
    trackPaidOrder(await api.printOrder(pending.projectId));
  } catch {
    /* tenta de novo na próxima atualização da página */
  }
}

export function resetAdMeasurementForTests() {
  sentPreviews.clear();
  delete window.fbq;
  delete window._fbq;
  document.querySelectorAll('script[src*="connect.facebook.net"]').forEach((node) => node.remove());
}
