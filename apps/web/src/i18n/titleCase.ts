import type { Lang } from "./lang";

const SMALL_WORDS: Record<Lang, Set<string>> = {
  pt: new Set("a o as os e de do da dos das em no na nos nas um uma uns umas por pelo pela pelos pelas para com sem ou que se ao aos à às num numa".split(" ")),
  en: new Set("a an the and or nor of to in on at by for from with as but via per".split(" ")),
  es: new Set("a al de del el la los las lo un una unos unas y e o u en con sin por para que se".split(" ")),
};

/**
 * Título no estilo "Passo a Passo" (André, 29/12/2026): cada palavra começa com maiúscula,
 * menos as palavrinhas de ligação. Marcadores {{assim}} e siglas ficam como estão.
 */
export function titleCase(text: string, lang: Lang): string {
  let first = true;
  return text.replace(/\{\{[^}]*\}\}|\p{L}[\p{L}\p{M}'’-]*|[.:!?]/gu, (token) => {
    if (/^[.:!?]$/.test(token)) {
      first = true;
      return token;
    }
    const start = first;
    first = false;
    if (token.startsWith("{{") || (!start && SMALL_WORDS[lang].has(token))) return token;
    return token[0].toLocaleUpperCase() + token.slice(1);
  });
}
