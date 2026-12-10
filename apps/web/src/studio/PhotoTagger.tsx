import { useState, type MouseEvent } from "react";

/**
 * Foto com várias pessoas (09/12/2026, pedido do André): a família toca em cada
 * pessoa da foto e escolhe quem é. É uma marcação feita à mão, sem análise
 * automática de rosto. A posição (x, y de 0 a 1) vai junto com a foto para a IA
 * saber de quem é cada rosto.
 */
export type PhotoTag = { name: string; x: number; y: number };

const COPY = {
  pt: {
    lead: "Toque no rosto de cada pessoa da foto e escolha quem é.",
    tapArea: "Foto com várias pessoas. Toque em uma pessoa para dizer quem é.",
    who: "Quem é esta pessoa?",
    cancel: "Cancelar",
    remove: (name: string) => `Tirar a marcação de ${name}`,
    done: (names: string) => `Marcados: ${names}.`,
    none: "Ninguém marcado ainda.",
    allTagged: "Todos já estão marcados. Para trocar, tire uma marcação.",
  },
  en: {
    lead: "Tap each person's face in the photo and choose who it is.",
    tapArea: "Photo with several people. Tap a person to say who it is.",
    who: "Who is this person?",
    cancel: "Cancel",
    remove: (name: string) => `Remove the tag for ${name}`,
    done: (names: string) => `Tagged: ${names}.`,
    none: "Nobody tagged yet.",
    allTagged: "Everyone is already tagged. To change it, remove a tag.",
  },
  es: {
    lead: "Toca la cara de cada persona de la foto y elige quién es.",
    tapArea: "Foto con varias personas. Toca a una persona para decir quién es.",
    who: "¿Quién es esta persona?",
    cancel: "Cancelar",
    remove: (name: string) => `Quitar la marca de ${name}`,
    done: (names: string) => `Marcados: ${names}.`,
    none: "Nadie marcado todavía.",
    allTagged: "Todos ya están marcados. Para cambiar, quita una marca.",
  },
} as const;

const round = (value: number) => Math.round(Math.min(1, Math.max(0, value)) * 1000) / 1000;

export function PhotoTagger({ url, names, tags, onChange, lang }: {
  url: string;
  names: string[];
  tags: PhotoTag[];
  onChange: (tags: PhotoTag[]) => void;
  lang: "pt" | "en" | "es";
}) {
  const t = COPY[lang];
  const [pending, setPending] = useState<{ x: number; y: number } | null>(null);
  const free = names.filter((name) => !tags.some((tag) => tag.name === name));

  function tap(event: MouseEvent<HTMLButtonElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    // Pelo teclado não há ponto de toque: marca no meio da foto.
    const keyboard = event.detail === 0 || !box.width || !box.height;
    const x = keyboard ? 0.5 : (event.clientX - box.left) / box.width;
    const y = keyboard ? 0.5 : (event.clientY - box.top) / box.height;
    setPending({ x: round(x), y: round(y) });
  }

  function choose(name: string) {
    if (!pending) return;
    onChange([...tags.filter((tag) => tag.name !== name), { name, ...pending }]);
    setPending(null);
  }

  return (
    <div className="studio-photo-tagger" data-testid="studio-photo-tagger">
      <p className="studio-photo-tagger-lead">{t.lead}</p>
      <div className="studio-photo-tagger-frame">
        <button type="button" className="studio-photo-tagger-tap" aria-label={t.tapArea}
          data-testid="studio-photo-tag-area" onClick={tap}>
          <img src={url} alt="" />
        </button>
        {tags.map((tag) => (
          <span key={tag.name} className="studio-photo-tag" style={{ left: `${tag.x * 100}%`, top: `${tag.y * 100}%` }}>
            <span className="studio-photo-tag-dot" aria-hidden="true" />
            <span className="studio-photo-tag-name">{tag.name}</span>
            <button type="button" aria-label={t.remove(tag.name)} data-testid="studio-photo-tag-remove"
              onClick={() => onChange(tags.filter((item) => item.name !== tag.name))}>×</button>
          </span>
        ))}
        {pending && (
          <span className="studio-photo-tag is-pending" style={{ left: `${pending.x * 100}%`, top: `${pending.y * 100}%` }} aria-hidden="true">
            <span className="studio-photo-tag-dot" />
          </span>
        )}
      </div>
      {pending && (
        <div className="studio-photo-tag-chooser" role="group" aria-label={t.who} data-testid="studio-photo-tag-chooser">
          <p>{free.length ? t.who : t.allTagged}</p>
          <div>
            {free.map((name) => (
              <button key={name} type="button" className="kbtn kbtn-soft" onClick={() => choose(name)}>{name}</button>
            ))}
            <button type="button" className="studio-photo-tag-cancel" onClick={() => setPending(null)}>{t.cancel}</button>
          </div>
        </div>
      )}
      <p className="muted field-hint" role="status">
        {tags.length ? t.done(tags.map((tag) => tag.name).join(", ")) : t.none}
      </p>
    </div>
  );
}
