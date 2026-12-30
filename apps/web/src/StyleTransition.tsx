import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import type { Lang } from "./i18n/lang";
import "./style-transition.css";

const exUrl = (file: string) => `${import.meta.env.BASE_URL}exemplos/${file}`;

// Pedido do André (29/12/2026): depois do "Passo a Passo", a foto original e as duas opções
// (Realista e Cartoon) lado a lado, em molduras douradas, com o livro "Meu Pai, Meu Herói".
// São recortes da foto do Passo a Passo e das duas capas, no mesmo enquadramento. Nada é enviado nem gerado aqui.
const COPY = {
  pt: {
    title: "Uma Foto, Duas Opções",
    lead: "Envie uma foto e escolha como a sua família aparece no livro: com o rosto de verdade, em Realista, ou como desenho animado, em Cartoon.",
    tap: "Toque em uma imagem para ver de perto.",
    foto: ["Foto Original", "A foto da família, do jeito que saiu do celular."],
    realista: ["Realista", "O rosto de cada um continua real e o cenário vira ilustração."],
    cartoon: ["Cartoon", "As pessoas e o cenário viram desenho animado."],
    note: "Exemplo ilustrativo. O resultado varia de acordo com a foto.",
    books: { realista: "Ver Livros em Realista", cartoon: "Ver Livros em Cartoon" },
    drag: "Arraste e compare", open: "Ver de perto", close: "Fechar",
    pause: "Pausar animação", play: "Continuar animação", compare: "Comparar a foto com o estilo",
  },
  en: {
    title: "One Photo, Two Options",
    lead: "Send a photo and choose how your family appears in the book: with their real faces, in Realistic, or as animated characters, in Cartoon.",
    tap: "Tap an image for a closer look.",
    foto: ["Original Photo", "Your family photo, just as you took it."],
    realista: ["Realistic", "The faces stay real and the scene is illustrated."],
    cartoon: ["Cartoon", "The people and the scene become a cartoon."],
    note: "Illustrative example. Results vary with the photo.",
    books: { realista: "See Realistic Books", cartoon: "See Cartoon Books" },
    drag: "Drag and compare", open: "Closer look", close: "Close",
    pause: "Pause animation", play: "Resume animation", compare: "Compare the photo with the style",
  },
  es: {
    title: "Una Foto, Dos Opciones",
    lead: "Envía una foto y elige cómo aparece tu familia en el libro: con su rostro real, en Realista, o como dibujo animado, en Cartoon.",
    tap: "Toca una imagen para verla de cerca.",
    foto: ["Foto Original", "La foto de la familia, tal como salió del celular."],
    realista: ["Realista", "El rostro de cada uno sigue real y el escenario se ilustra."],
    cartoon: ["Cartoon", "Las personas y el escenario se vuelven dibujo animado."],
    note: "Ejemplo ilustrativo. El resultado varía según la foto.",
    books: { realista: "Ver Libros en Realista", cartoon: "Ver Libros en Cartoon" },
    drag: "Desliza y compara", open: "Ver de cerca", close: "Cerrar",
    pause: "Pausar animación", play: "Continuar animación", compare: "Comparar la foto con el estilo",
  },
} as const;

const FRAMES = ["foto", "realista", "cartoon"] as const;
type Frame = (typeof FRAMES)[number];
/** "Nossos Livros" de cada estilo, o mesmo destino dos botões Realista e Cartoon do menu. */
const BOOKS_HREF = { realista: "/#catalogo", cartoon: "/cartoon#catalogo" } as const;
const FRAME_IMG: Record<Frame, string> = {
  foto: "estilo-pai-foto.webp", realista: "estilo-pai-realista.webp", cartoon: "estilo-pai-cartoon.webp",
};

const RESUME_MS = 4000;

/** A linha corre sozinha; quando a pessoa arrasta, ela é quem manda, e a animação volta depois. */
function TransitionMedia({ style, label, compare, toggle, paused, onToggle }: {
  style: Exclude<Frame, "foto">; label: string; compare: string; toggle: string; paused: boolean; onToggle: () => void;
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
    <div className={`st-media st-${style}${pos === null ? "" : " is-manual"}`} style={{ "--pos": `${pos ?? 50}%` } as CSSProperties}>
      <img src={exUrl(FRAME_IMG[style])} alt={label} loading="lazy" draggable={false} />
      <img className="st-photo" src={exUrl(FRAME_IMG.foto)} alt="" loading="lazy" draggable={false} />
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

/** Imagem de perto. Em Realista e Cartoon, a linha passa pela foto e a pessoa pode arrastar. */
function ZoomDialog({ frame, lang, books, onClose }: { frame: Frame; lang: Lang; books: boolean; onClose: () => void }) {
  const t = COPY[lang];
  const [name, text] = t[frame];
  const [paused, setPaused] = useState(false);
  const closeRef = useRef<HTMLButtonElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => opener?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") { onClose(); return; }
      if (event.key !== "Tab") return;
      const items = [...boxRef.current!.querySelectorAll<HTMLElement>("button, input, a[href]")];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === items[0]) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); items[0].focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="st-zoom" onClick={(event) => { if (event.target === event.currentTarget) onClose(); }} data-testid="landing-style-zoom">
      <div ref={boxRef} className={`st-zoom-box${paused ? "" : " is-running"}`} role="dialog" aria-modal="true" aria-label={name}>
        <button ref={closeRef} type="button" className="st-zoom-close" aria-label={t.close} onClick={onClose}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" aria-hidden><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
        {frame === "foto"
          ? <div className="st-media"><img src={exUrl(FRAME_IMG.foto)} alt={name} /></div>
          : <TransitionMedia style={frame} label={name} compare={t.compare} toggle={paused ? t.play : t.pause}
              paused={paused} onToggle={() => setPaused((value) => !value)} />}
        <h3>{name}</h3>
        <p>{text}{frame === "foto" ? null : <> <span className="st-invite">{t.drag}.</span></>}</p>
        {books && frame !== "foto" ? <a className="kbtn kbtn-blue st-books" href={BOOKS_HREF[frame]} onClick={onClose} data-testid="landing-style-books">{t.books[frame]}</a> : null}
      </div>
    </div>
  );
}

/** Uma foto e, ao lado, a mesma família em Realista e em Cartoon.
 *  `books={false}` no Estúdio: sair para a vitrine perderia o que a pessoa já preencheu. */
export function StyleTransition({ lang, books = true }: { lang: Lang; books?: boolean }) {
  const t = COPY[lang];
  const [zoom, setZoom] = useState<Frame | null>(null);
  const close = useCallback(() => setZoom(null), []);
  return (
    <section className="ksection ksection-como st-section" id="estilos" data-testid="landing-styles">
      <div className="como-panel">
        <h2 className="ktitle">{t.title}</h2>
        <p className="st-lead">{t.lead}</p>
        <p className="st-tap">{t.tap}</p>
        <div className="st-row">
          {FRAMES.map((frame) => (
            <button type="button" key={frame} className={`st-frame st-frame-${frame}`} aria-label={`${t.open}: ${t[frame][0]}`} aria-haspopup="dialog"
              onClick={() => setZoom(frame)} data-testid={`landing-style-${frame}`}>
              <img src={exUrl(FRAME_IMG[frame])} alt="" loading="lazy" draggable={false} />
              <span className="st-name">{t[frame][0]}</span>
            </button>
          ))}
        </div>
        <p className="st-note">{t.note}</p>
      </div>
      {zoom ? <ZoomDialog frame={zoom} lang={lang} books={books} onClose={close} /> : null}
    </section>
  );
}
