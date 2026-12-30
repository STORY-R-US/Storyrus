import { useEffect, useSyncExternalStore } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  adMeasurementEnabled,
  isPublicPage,
  prepareAdMeasurement,
  readAdConsent,
  setAdConsent,
  subscribeAdConsent,
  trackPageView,
} from "./adMeasurement";
import { isBackendWarming, subscribeBackendConnection } from "./backendConnection";
import { LANG_CHANGE_EVENT, readStoredLang } from "./i18n/lang";
import { OWNER_PAGES } from "./ownerPages";

const COPY = {
  pt: {
    label: "Aviso de cookies",
    text: "Podemos medir nossos anúncios? Com a sua permissão, o Pixel da Meta mostra quais anúncios trazem visitas, prévias e compras. Não enviamos fotos, nomes nem histórias. Se recusar, o site funciona igual.",
    accept: "Aceitar",
    refuse: "Recusar",
    more: "Saiba Mais",
    allowed: "A medição de anúncios está permitida neste navegador.",
    blocked: "A medição de anúncios não está permitida neste navegador.",
    allow: "Permitir Medição de Anúncios",
    block: "Não Permitir Medição de Anúncios",
  },
  en: {
    label: "Cookie notice",
    text: "May we measure our ads? With your permission, the Meta Pixel shows us which ads bring visits, previews and purchases. We never send photos, names or stories. If you decline, the site works just the same.",
    accept: "Accept",
    refuse: "Decline",
    more: "Learn More",
    allowed: "Ad measurement is allowed in this browser.",
    blocked: "Ad measurement is not allowed in this browser.",
    allow: "Allow Ad Measurement",
    block: "Do Not Allow Ad Measurement",
  },
  es: {
    label: "Aviso de cookies",
    text: "¿Podemos medir nuestros anuncios? Con tu permiso, el Píxel de Meta muestra qué anuncios traen visitas, vistas previas y compras. No enviamos fotos, nombres ni historias. Si lo rechazas, el sitio funciona igual.",
    accept: "Aceptar",
    refuse: "Rechazar",
    more: "Más Información",
    allowed: "La medición de anuncios está permitida en este navegador.",
    blocked: "La medición de anuncios no está permitida en este navegador.",
    allow: "Permitir la Medición de Anuncios",
    block: "No Permitir la Medición de Anuncios",
  },
};

function subscribeLang(listener: () => void) {
  window.addEventListener(LANG_CHANGE_EVENT, listener);
  return () => window.removeEventListener(LANG_CHANGE_EVENT, listener);
}
// Só lê o idioma: quem detecta o país e muda o <html lang> é a própria página.
const useSiteLang = () => useSyncExternalStore(subscribeLang, () => readStoredLang());
const useAdConsent = () => useSyncExternalStore(subscribeAdConsent, readAdConsent);

/** Aviso de cookies e contagem de visitas. Sem o ID do Pixel, não faz nada. */
export function AdConsent() {
  return adMeasurementEnabled() ? <ConsentNotice /> : null;
}

function ConsentNotice() {
  const { pathname } = useLocation();
  const lang = useSiteLang();
  const choice = useAdConsent();
  const warming = useSyncExternalStore(subscribeBackendConnection, isBackendWarming);
  useEffect(() => {
    if (choice !== "granted") return;
    if (isPublicPage(pathname)) trackPageView();
    else if (pathname === "/app" || pathname === "/meus-pedidos") prepareAdMeasurement();
  }, [choice, pathname]);
  // O aviso de conexão ocupa o mesmo canto da tela e cobriria os botões.
  if (choice || warming || OWNER_PAGES.some((page) => page.path === pathname)) return null;
  const t = COPY[lang];
  return (
    <section className="ad-consent" aria-label={t.label} data-testid="ad-consent">
      <p>
        {t.text} <Link to={lang === "en" ? "/privacy" : "/privacidade"}>{t.more}</Link>
      </p>
      <div className="ad-consent-actions">
        <button type="button" className="ad-consent-button" onClick={() => setAdConsent("denied")}>{t.refuse}</button>
        <button type="button" className="ad-consent-button" onClick={() => setAdConsent("granted")}>{t.accept}</button>
      </div>
    </section>
  );
}

/** Na política de privacidade: mostra a escolha atual e deixa mudar. */
export function AdConsentReview() {
  return adMeasurementEnabled() ? <ConsentReview /> : null;
}

function ConsentReview() {
  const lang = useSiteLang();
  const choice = useAdConsent();
  const t = COPY[lang];
  const granted = choice === "granted";
  return (
    <div className="ad-consent-review">
      <p role="status">{granted ? t.allowed : t.blocked}</p>
      <button type="button" className="kbtn kbtn-soft" onClick={() => setAdConsent(granted ? "denied" : "granted")}>
        {granted ? t.block : t.allow}
      </button>
    </div>
  );
}
