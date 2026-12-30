import { detectCountryByIp } from "./i18n/lang";
import { COUNTRY_GROUPS } from "./signupRegions";

const LISTED = new Set(COUNTRY_GROUPS.flatMap((group) => group.countries.map((country) => country.code)));

/** Região do idioma do navegador: "es-CL" → "CL". Sem região (ou região fora da lista), nada. */
export function countryFromNavigator(languages: readonly string[]): string | null {
  for (const tag of languages) {
    const region = tag.split("-").slice(1).find((part) => /^[a-z]{2}$/i.test(part))?.toUpperCase();
    if (region && LISTED.has(region)) return region;
  }
  return null;
}

/**
 * País sugerido no cadastro: o do IP. Se a consulta falhar, a região do navegador.
 * Devolve null quando não dá para saber; a pessoa sempre pode trocar.
 */
export async function detectVisitorCountry(signal?: AbortSignal): Promise<string | null> {
  try {
    const byIp = await detectCountryByIp(signal);
    if (byIp) return LISTED.has(byIp) ? byIp : null;
  } catch {
    /* sem rede ou consulta bloqueada */
  }
  return countryFromNavigator(navigator.languages ?? [navigator.language]);
}
