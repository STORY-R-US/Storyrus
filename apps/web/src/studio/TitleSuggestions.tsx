import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useStudioI18n } from "./useStudioI18n";
import { tidyTitleCase } from "./titleCase";
import { serviceUnavailable } from "./generationError";

const COPY = {
  pt: {
    heading: "Ou Peça Novas Ideias à IA", description: "A IA lê o tema e a história do livro para sugerir cinco novos títulos. Escolha seu favorito e depois clique em Atualizar Título. Sem clicar, o título não muda.",
    guidance: "Como Deve Ser o Título? (Opcional)", placeholder: "Ex.: mais divertido, curto ou com um toque de aventura",
    generate: "Sugerir 5 Títulos com IA", loading: "A IA está preparando cinco sugestões…", again: "Gerar Outras 5 Opções com IA",
    results: "Sugestões Geradas pela IA", choose: "Escolher", selected: "Selecionado", failure: "Não foi possível gerar as sugestões. Tente novamente.",
  },
  en: {
    heading: "Or Ask AI for New Ideas", description: "AI uses the book's theme and story to suggest five new titles. Choose your favorite, then click Update Title. Without clicking, the title does not change.",
    guidance: "What Should the Title Be Like? (Optional)", placeholder: "E.g. more playful, shorter or more adventurous",
    generate: "Suggest 5 Titles with AI", loading: "AI is preparing five suggestions…", again: "Generate 5 More Options with AI",
    results: "AI-Generated Suggestions", choose: "Choose", selected: "Selected", failure: "Could not generate suggestions. Please try again.",
  },
  es: {
    heading: "O Pide Nuevas Ideas a la IA", description: "La IA usa el tema y la historia del libro para sugerir cinco títulos nuevos. Elige tu favorito y después haz clic en Actualizar Título. Sin hacer clic, el título no cambia.",
    guidance: "¿Cómo Debe Ser el Título? (Opcional)", placeholder: "Ej.: más divertido, corto o con un toque de aventura",
    generate: "Sugerir 5 Títulos con IA", loading: "La IA está preparando cinco sugerencias…", again: "Generar Otras 5 Opciones con IA",
    results: "Sugerencias Generadas por IA", choose: "Elegir", selected: "Seleccionado", failure: "No se pudieron generar las sugerencias. Inténtalo de nuevo.",
  },
};

export function TitleSuggestions({ projectId, currentTitle, selectedTitle, disabled, onSelect }: {
  projectId: string; currentTitle: string; selectedTitle: string; disabled: boolean; onSelect: (title: string) => void;
}) {
  const { lang, t: studio } = useStudioI18n();
  const t = COPY[lang];
  const [guidance, setGuidance] = useState("");
  const [titles, setTitles] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);
  useEffect(() => {
    request.current += 1;
    setTitles([]);
    setError("");
    setLoading(false);
    return () => { request.current += 1; };
  }, [projectId, currentTitle]);

  async function generate() {
    if (disabled || loading) return;
    const id = ++request.current;
    setLoading(true);
    setError("");
    try {
      const result = await api.suggestPreviewTitles(projectId, guidance.trim());
      if (id === request.current) setTitles(result.titles.map(tidyTitleCase));
    } catch (e) {
      const message = (e as Error).message;
      if (id === request.current) setError(serviceUnavailable(message) ? studio.serviceUnavailable : message || t.failure);
    } finally {
      if (id === request.current) setLoading(false);
    }
  }

  return (
    <section className="master-title-suggestions" aria-label={t.heading}>
      <h4>{t.heading}</h4>
      <label className="studio-field">
        {t.guidance}
        <textarea value={guidance} onChange={(e) => setGuidance(e.target.value)} maxLength={500}
          rows={2} placeholder={t.placeholder} disabled={disabled || loading} />
      </label>
      <button type="button" className="kbtn kbtn-soft" disabled={disabled || loading} onClick={() => void generate()}>
        {loading ? t.loading : titles.length ? t.again : t.generate}
      </button>
      <div aria-live="polite" aria-busy={loading}>
        {loading && <p className="master-title-hint" role="status">{t.loading}</p>}
        {error && <p className="studio-error" role="alert">{error}</p>}
        {titles.length > 0 && (
          <ol className="master-title-options" aria-label={t.results}>
            {titles.map((title) => (
              <li key={title}>
                <button type="button" className={selectedTitle === title ? "is-selected" : ""}
                  aria-pressed={selectedTitle === title} disabled={disabled || loading} onClick={() => onSelect(title)}>
                  <span>{title}</span><span className="master-title-choice">{selectedTitle === title ? t.selected : t.choose}</span>
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
