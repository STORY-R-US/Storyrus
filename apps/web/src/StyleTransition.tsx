import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { Lang } from "./i18n/lang";
import "./style-transition.css";

const exUrl = (file: string) => `${import.meta.env.BASE_URL}exemplos/${file}`;

// Pedido do André (15/12/2026): três cards entre "Como funciona" e "Passo a passo".
// Só exemplos prontos do catálogo: nada é enviado nem gerado aqui.
const COPY = {
  pt: {
    title: "Veja a foto virar personagem",
    drag: "Arraste e compare",
    photo: ["Foto original", "A foto da criança, do jeito que saiu do celular."],
    realista: ["Realista", "O rosto continua real e o cenário vira ilustração."],
    cartoon: ["Cartoon", "A criança e o cenário viram desenho animado."],
    note: "Exemplo ilustrativo. O resultado varia de acordo com a foto.",
    pause: "Pausar animação", play: "Continuar animação", compare: "Comparar a foto com o estilo",
  },
  en: {
    title: "See the Photo Come Alive",
    drag: "Drag and compare",
    photo: ["Original photo", "Your child's photo, just as you took it."],
    realista: ["Realistic", "The face stays real and the scene is illustrated."],
    cartoon: ["Cartoon", "The child and the scene become a cartoon."],
    note: "Illustrative example. Results vary with the photo.",
    pause: "Pause animation", play: "Resume animation", compare: "Compare the photo with the style",
  },
  es: {
    title: "Mira la foto cobrar vida",
    drag: "Desliza y compara",
    photo: ["Foto original", "La foto del niño, tal como salió del celular."],
    realista: ["Realista", "El rostro sigue real y el escenario se ilustra."],
    cartoon: ["Cartoon", "El niño y el escenario se vuelven dibujo animado."],
    note: "Ejemplo ilustrativo. El resultado varía según la foto.",
    pause: "Pausar animación", play: "Continuar animación", compare: "Comparar la foto con el estilo",
  },
} as const;

const STYLES = ["realista", "cartoon"] as const;

const RESUME_MS = 4000;

/** A linha corre sozinha; quando a pessoa arrasta, ela é quem manda, e a animação volta depois. */
function TransitionMedia({ style, label, compare, toggle, paused, onToggle }: {
  style: (typeof STYLES)[number]; label: string; compare: string; toggle: string; paused: boolean; onToggle: () => void;
}) {
  const [pos, setPos] = useState<number | null>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const drag = (value: number) => {
    setPos(value);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setPos(null), RESUME_MS);
  };
  return (
    <div className={`st-media${pos === null ? "" : " is-manual"}`} style={{ "--pos": `${pos ?? 50}%` } as CSSProperties}>
      <img className="st-art" src={exUrl(`estilo-cena-${style}.webp`)} alt={label} loading="lazy" draggable={false} />
      <img className="st-photo" src={exUrl("estilo-foto.webp")} alt="" loading="lazy" draggable={false} />
      <span className="st-line" aria-hidden><span className="st-knob">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M9 6l-6 6 6 6M15 6l6 6-6 6" /></svg>
      </span></span>
      <input className="st-range" type="range" min={0} max={100} value={pos ?? 50} aria-label={`${compare}: ${label}`}
        onChange={(event) => drag(Number(event.target.value))} data-testid={`landing-style-${style}-range`} />
      <button type="button" className="st-toggle" aria-label={toggle} aria-pressed={paused} onClick={onToggle}>
        <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden><path d={paused ? "M8 5.5v13l11-6.5z" : "M7 5.500h3.500v13H7zM13.500 5.500H17v13h-3.500z"} /></svg>
      </button>
    </div>
  );
}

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
              <TransitionMedia style={style} label={t[style][0]} compare={t.compare} toggle={paused ? t.play : t.pause}
                paused={paused} onToggle={() => setPaused((value) => !value)} />
              <figcaption>{t[style][1]}</figcaption>
            </figure>
          ))}
        </div>
        {/* Pedido da Ana (16/12/2026): convite em amarelo embaixo dos cards, na mesma linha da nota. */}
        <p className="st-note" data-testid="landing-style-note"><span className="st-invite">{t.drag}</span><span className="st-sep" aria-hidden> · </span>{t.note}</p>
      </div>
    </section>
  );
}
