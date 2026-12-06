/**
 * Nomes das outras pessoas do livro, para o "Quem é?" de cada foto (06/12/2026).
 * Vem dos campos "Também aparece" e "Outros personagens", separados por vírgula,
 * ponto e vírgula ou "e" / "y" / "and". O protagonista fica de fora.
 */
export function peopleNames(fields: string[], hero: string): string[] {
  const heroKey = hero.trim().toLocaleLowerCase();
  const seen = new Set<string>();
  const names: string[] = [];
  for (const field of fields) {
    for (const part of (field || "").split(/[,;/\n]|\s+(?:e|y|and)\s+/i)) {
      const name = part.trim().replace(/\s+/g, " ").slice(0, 60);
      const key = name.toLocaleLowerCase();
      if (!name || key === heroKey || seen.has(key)) continue;
      seen.add(key);
      names.push(name);
    }
  }
  return names.slice(0, 6);
}
