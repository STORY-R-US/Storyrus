import { enUS, esES, ptBR } from "@clerk/localizations";
import type { Lang } from "./i18n/lang";
import { titleCase } from "./i18n/titleCase";

// The bundled Spanish locale omits the combined sign-in/sign-up heading.
const clerkSpanish = {
  ...esES,
  signIn: {
    ...esES.signIn,
    start: {
      ...esES.signIn?.start,
      titleCombined: "Continuar en {{applicationName}}",
      subtitleCombined: "Inicia sesión o crea una cuenta para continuar.",
    },
  },
};

const BUNDLES = { pt: ptBR, en: enUS, es: clerkSpanish };

/** Títulos, botões, links e nomes de campos; explicações e erros continuam como frase. */
const TITLE_KEY = /^(title|blockButton|socialButtonsBlockButton|formButton|formFieldLabel|formFieldAction|formFieldHintText__optional|footerActionLink|footerPageLink|actionLink|backButton|backLink|resendButton|lastAuthenticationStrategy)/;

function withTitles<T>(value: T, lang: Lang, key = ""): T {
  if (typeof value === "string") return (TITLE_KEY.test(key) ? titleCase(value, lang) : value) as T;
  if (!value || typeof value !== "object" || Array.isArray(value)) return value;
  return Object.fromEntries(Object.entries(value).map(([name, item]) => [name, withTitles(item, lang, name)])) as T;
}

const CACHE = new Map<Lang, (typeof BUNDLES)["pt"]>();

/** Textos da tela de entrar e criar conta (Clerk), com os títulos no mesmo estilo do site. */
export function clerkLocalization(lang: Lang) {
  const ready = CACHE.get(lang) ?? withTitles<(typeof BUNDLES)["pt"]>(BUNDLES[lang], lang);
  CACHE.set(lang, ready);
  return ready;
}
