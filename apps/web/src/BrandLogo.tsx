import { useSyncExternalStore } from "react";
import compactLight from "./assets/brand/logo-compacto-claro.svg";
import compactDark from "./assets/brand/logo-compacto-escuro.svg";
import enLight from "./assets/brand/logo-en-claro.svg";
import enDark from "./assets/brand/logo-en-escuro.svg";
import esLight from "./assets/brand/logo-es-claro.svg";
import esDark from "./assets/brand/logo-es-escuro.svg";
import ptLight from "./assets/brand/logo-pt-claro.svg";
import ptDark from "./assets/brand/logo-pt-escuro.svg";
import type { Lang } from "./i18n/lang";

// Logo aprovado em 15/12/2026 (opção A: livro aberto no lugar da estrela do R).
// Os três idiomas têm a mesma medida, então trocar o idioma não mexe no topo.
const LOGOS = {
  light: { pt: ptLight, en: enLight, es: esLight, compact: compactLight },
  dark: { pt: ptDark, en: enDark, es: esDark, compact: compactDark },
} as const;

function subscribe(onChange: () => void): () => void {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}
const isLight = () => document.documentElement.getAttribute("data-theme") === "light";

/** Logo no idioma e no tema da página. `compactBelow` usa a versão empilhada em telas estreitas;
 * `onWhite` é para os cartões que são brancos nos dois temas (entrar, cadastro, conta). */
export function BrandLogo({ lang = "pt", className, compactBelow, onWhite = false }: {
  lang?: Lang; className?: string; compactBelow?: number; onWhite?: boolean;
}) {
  const light = useSyncExternalStore(subscribe, isLight, () => false);
  const set = LOGOS[light || onWhite ? "light" : "dark"];
  const img = <img src={set[lang]} alt="Story R Us" className={className} />;
  if (!compactBelow) return img;
  return (
    <picture className="brand-picture">
      <source media={`(max-width: ${compactBelow - 1}px)`} srcSet={set.compact} />
      {img}
    </picture>
  );
}
