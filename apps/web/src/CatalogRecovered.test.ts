import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import books from "./catalogRecovered20261130.json";
import { catalogCoverFile, catalogEntry, catalogSections } from "./Landing";
import { catalogModel } from "./catalogModel";
import { localizedExample } from "./localizedExamples";
import { parsePtCatalog } from "./catalogSeo";

describe("recovered Cristobal, Ana Clara and family books", () => {
  it("adds stable routes without reactivating the retired Cristobal or replacing books", () => {
    const seo = parsePtCatalog(readFileSync(resolve("src/Landing.tsx"), "utf8"));
    expect(seo).toHaveLength(141);
    expect(books.map(b => b.catalog_index)).toEqual([148, 149, 150]);
    expect(seo.some(b => b.index === 4)).toBe(false);
    for (const book of books) expect(seo.find(b => b.index === book.catalog_index)?.title).toBe(book.locales.pt.t);
  });

  it("shares order and themes in both styles and resolves all 54 localized scenes", () => {
    const assets = new Set<string>();
    const topology = (sections: ReturnType<typeof catalogSections>) => sections.map(s => [s.id, s.subs.map(sub => [sub.id, sub.books.map(b => b.catalogI)])]);
    const expected = topology(catalogSections("pt", "photo"));
    for (const lang of ["pt", "en", "es"] as const) {
      for (const style of ["realistic", "cartoon"] as const) {
        const variant = style === "cartoon" ? "cartoon" : "photo";
        const sections = catalogSections(lang, variant);
        expect(topology(sections)).toEqual(expected);
        for (const book of books) {
          const index = book.catalog_index;
          expect(catalogEntry(lang, index)).toMatchObject({ t: book.locales[lang].t, theme: book.theme_id });
          const shelf = sections.flatMap(s => s.subs).find(s => s.id === book.theme_id)!;
          expect(shelf.books.map(b => b.catalogI)).toContain(index);
          const model = catalogModel(`catalog-${style}-${index}`)!;
          expect(model.available).toBe(true);
          expect(model.titles[lang]).toBe(book.locales[lang].t);
          for (const role of ["cover", "page", "holding"] as const) {
            const file = `recovered-20261130/${index}/${style}/${role}-${lang}.webp`;
            expect(localizedExample(model.sources[role], lang)).toBe(file);
            expect(existsSync(resolve("public/exemplos", file))).toBe(true);
            if (role === "cover") expect(catalogCoverFile(index, lang, variant)).toBe(file);
            assets.add(file);
          }
        }
        const biblical = sections.flatMap(s => s.subs).find(s => s.id === "biblico")!;
        expect(biblical.books.some(b => [148, 149, 150].includes(b.catalogI!))).toBe(false);
        expect(sections.flatMap(s => s.subs).find(s => s.id === "family_love")!.books.map(b => b.catalogI)).toContain(150);
      }
    }
    expect(assets.size).toBe(54);
  });
});
