import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import books from "./catalogEducational20261130.json";
import { catalogCoverFile, catalogEntry, catalogSections } from "./Landing";
import { catalogModel } from "./catalogModel";
import { localizedExample } from "./localizedExamples";
import { parsePtCatalog } from "./catalogSeo";

describe("29 approved educational books", () => {
  it("adds 29 stable URLs to search indexing without replacing any previous book", () => {
    expect(books.map(b => b.catalog_index)).toEqual(Array.from({ length: 29 }, (_, i) => i + 119));
    const seo = parsePtCatalog(readFileSync(resolve("src/Landing.tsx"), "utf8"));
    expect(seo).toHaveLength(138);
    for (const book of books) expect(seo.find(b => b.index === book.catalog_index)?.title).toBe(book.locales.pt.t);
  });

  it("uses 522 distinct approved localized assets with matching models and category order", () => {
    const assets = new Set<string>();
    for (const lang of ["pt", "en", "es"] as const) {
      const realistic = catalogSections(lang, "photo");
      const cartoon = catalogSections(lang, "cartoon");
      const topology = (sections: typeof realistic) => sections.map(s => [s.id, s.subs.map(sub => [sub.id, sub.books.map(b => b.catalogI)])]);
      expect(topology(cartoon)).toEqual(topology(realistic));
      expect(topology(realistic)).toEqual(topology(catalogSections("pt", "photo")));
      for (const book of books) {
        const index = book.catalog_index;
        expect(catalogEntry(lang, index)).toMatchObject({ t: book.locales[lang].t, story: book.locales[lang].p, theme: book.theme_id });
        const shelf = realistic.find(s => s.id === "educativo")!.subs.find(s => s.id === book.theme_id);
        expect(shelf?.books.map(b => b.catalogI)).toContain(index);
        for (const style of ["realistic", "cartoon"] as const) {
          const model = catalogModel(`catalog-${style}-${index}`)!;
          expect(model.available).toBe(true);
          expect(model.titles[lang]).toBe(book.locales[lang].t);
          for (const role of ["cover", "page", "holding"] as const) {
            const file = `educational-illustrative-20261201/${index}/${style}/${role}-${lang}.webp`;
            expect(localizedExample(model.sources[role], lang)).toBe(file);
            expect(localizedExample(`educational-illustrative-20261201/${index}/${style}/${role}-pt.webp`, lang)).toBe(file);
            expect(existsSync(resolve("public/exemplos", file))).toBe(true);
            expect(existsSync(resolve("../../backend/app/assets/composition_examples", model.sources[role]))).toBe(true);
            if (role === "cover") expect(catalogCoverFile(index, lang, style === "cartoon" ? "cartoon" : "photo")).toBe(file);
            assets.add(file);
          }
        }
      }
    }
    expect(assets.size).toBe(522);
  });
});
