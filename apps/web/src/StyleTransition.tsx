import { useEffect, useRef, useState } from "react";
import type { Lang } from "./i18n/lang";
import "./style-transition.css";

const exUrl = (file: string) => `${import.meta.env.BASE_URL}exemplos/${file}`;

// Pedido do André (15/12/2026): três cards entre "Como funciona" e "Passo a passo".
// Só exemplos prontos do catálogo: nada é enviado nem gerado aqui.
const COPY = {
  pt: {
    title: "Veja a foto virar personagem",
    photo: ["Foto original", "A foto da criança, do jeito que saiu do celular."],
    realista: ["Realista", "O rosto continua real e o cenário vira ilustração."],
    cartoon: ["Cartoon", "A criança e o cenário viram desenho animado."],
    note: "Exemplo ilustrativo. O resultado varia de acordo com a foto.",
    pause: "Pausar animação", play: "Continuar animação",
  },
  en: {
    title: "See the Photo Come Alive",
    photo: ["Original photo", "Your child's photo, just as you took it."],
    realista: ["Realistic", "The face stays real and the scene is illustrated."],
    cartoon: ["Cartoon", "The child and the scene become a cartoon."],
    note: "Illustrative example. Results vary with the photo.",
    pause: "Pause animation", play: "Resume animation",
  },
  es: {
    title: "Mira la foto cobrar vida",
    photo: ["Foto original", "La foto del niño, tal como salió del celular."],
    realista: ["Realista", "El rostro sigue real y el escenario se ilustra."],
    cartoon: ["Cartoon", "El niño y el escenario se vuelven dibujo animado."],
    note: "Ejemplo ilustrativo. El resultado varía según la foto.",
    pause: "Pausar animación", play: "Continuar animación",
  },
} as const;

const STYLES = ["realista", "cartoon"] as const;

/** Foto original e, ao lado, a mesma foto virando arte realista e cartoon. */
export function StyleTransition({ lang }: { lang: Lang }) {
  const t = COPY[lang];
  const gridRef = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  const [paused, setPaused] = useState(false);

  // A animação só roda com os cards na tela.
  useEffect(() => {
    const grid = gridRef.current;
    if (!grid || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { threshold: 0.2 });
    observer.observe(grid);
    return () => observer.disconnect();
  }, []);

  return (
    <section className="ksection ksection-como" id="estilos" data-testid="landing-styles">
      <div className="como-panel">
        <h2 className="ktitle">{t.title}</h2>
        <div ref={gridRef} className={`st-grid${visible && !paused ? " is-running" : ""}`}>
          <figure className="st-card" data-testid="landing-style-photo">
            <h3>{t.photo[0]}</h3>
            <div className="st-media"><img src={exUrl("estilo-foto.webp")} alt={t.photo[0]} loading="lazy" /></div>
            <figcaption>{t.photo[1]}</figcaption>
          </figure>
          {STYLES.map((style) => (
            <figure className={`st-card st-${style}`} key={style} data-testid={`landing-style-${style}`}>
              <h3>{t[style][0]}</h3>
              <button type="button" className="st-media" aria-label={paused ? t.play : t.pause}
                aria-pressed={paused} onClick={() => setPaused((value) => !value)}>
                <img className="st-art" src={exUrl(`estilo-cena-${style}.webp`)} alt={t[style][0]} loading="lazy" />
                <img className="st-photo" src={exUrl("estilo-foto.webp")} alt="" loading="lazy" />
                <span className="st-line" aria-hidden />
                {paused ? <span className="st-paused" aria-hidden><svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.5v13l11-6.5z" /></svg></span> : null}
              </button>
              <figcaption>{t[style][1]}</figcaption>
            </figure>
          ))}
        </div>
        <p className="st-note">{t.note}</p>
      </div>
    </section>
  );
}
