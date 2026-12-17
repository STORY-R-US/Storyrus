import { expect, test } from "./fixtures";
import { TEST_SESSION_TOKEN } from "./session";

const books = [[42, "grace-andar", "cartoon"], [41, "grace-aniversario", "cartoon"], [40, "tio-favorito", "cartoon"], [39, "meus-sobrinhos", "cartoon"], [68, "davi-brasil", "cartoon"], [33, "aventura", "realistic"], [57, "matteo-trator", "cartoon"], [68, "davi-brasil", "realistic"], [33, "aventura", "cartoon"], [38, "amem-se", "cartoon"], [30, "amor-avo", "cartoon"], [23, "lucas-max", "cartoon"], [19, "amor-tia", "cartoon"], [12, "mako", "cartoon"], [59, "natal-familia", "cartoon"], [56, "vovo-docura", "cartoon"], [55, "matteo-aniversario", "cartoon"], [54, "amor-que-cresce", "cartoon"], [53, "brilho-bailarina", "cartoon"], [52, "vovo-motor", "cartoon"], [51, "nonna-90", "cartoon"], [49, "ana-espaco", "cartoon"], [47, "tome-jesus", "cartoon"], [46, "vovo-vida-leve", "cartoon"], [45, "feliz-natal", "cartoon"], [44, "mamae-eu", "cartoon"], [43, "maria-mar", "cartoon"], [37, "quatro-geracoes", "cartoon"], [36, "mariajesus-hockey", "cartoon"], [35, "gael-economia", "realistic"], [35, "gael-economia", "cartoon"], [34, "bruno-animais", "cartoon"], [31, "pascoa", "cartoon"], [29, "tia-especial", "cartoon"], [28, "heroi-aranha", "cartoon"], [27, "heroi-policia", "cartoon"], [26, "heroi-bombeiro", "cartoon"], [25, "construtor", "cartoon"], [24, "esther-higiene", "cartoon"], [15, "rebeca", "cartoon"], [14, "raquel-papai", "cartoon"], [2, "antonio-bicicleta", "cartoon"], [1, "emilia-bailarina", "cartoon"], [0, "martin-goleiro", "cartoon"], [18, "noe", "cartoon"], [60, "enzo-dinossauro", "cartoon"], [21, "meupai-heroi", "cartoon"], [9, "natal", "cartoon"], [10, "nano", "cartoon"], [62, "sofia-princesa", "cartoon"], [62, "sofia-princesa", "realistic"], [63, "lia-cores", "cartoon"], [63, "lia-cores", "realistic"], [64, "bento-compartilhar", "cartoon"], [64, "bento-compartilhar", "realistic"], [65, "nina-boa-noite", "cartoon"], [65, "nina-boa-noite", "realistic"], [66, "theo-sentimentos", "cartoon"], [66, "theo-sentimentos", "realistic"], [67, "clara-miguel-casamento", "cartoon"], [67, "clara-miguel-casamento", "realistic"]] as const;

for (const lang of ["pt", "en", "es"]) {
  for (const width of [390, 1440]) {
    test(`new Cartoon books keep localized scenes and square covers in ${lang} at ${width}px`, async ({ page }) => {
      test.setTimeout(Math.max(90_000, books.length * 5_000));
      await page.setViewportSize({ width, height: 950 });
      await page.addInitScript(({ lang, token }) => {
        localStorage.setItem("lang", lang);
        localStorage.setItem("storyrus_token", token);
      }, { lang, token: TEST_SESSION_TOKEN });
      await page.route("**/v1/**", route => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith("/auth/me")) return route.fulfill({ json: {
          id: "cartoon-test", email: "cartoon@example.test", is_guest: false,
          email_verified: true, terms_accepted_at: "2026-10-30", adult_confirmed_at: "2026-10-30",
          full_name: "Ana", phone: "11999999999", street: "Rua de Teste", number: "1",
          city: "São Paulo", postal_code: "01310100", state: "SP", country: "BR", credits: 10,
        } });
        if (path.endsWith("/credits")) return route.fulfill({ json: { credits: 10 } });
        return route.fulfill({ json: [] });
      });
      let expectedCoverWidth = 0;
      for (const [index, slug, style] of books) {
        const revisedPhoto = style === "realistic" && index >= 62 && index <= 67;
        await page.goto(`/livro/${index}${style === "cartoon" ? "?modo=cartoon" : ""}`);
        const gallery = page.getByTestId("book-series");
        const image = gallery.locator("img");
        await expect(gallery.getByRole("tab")).toHaveCount(3);
        for (const [position, role] of ["capa", "pagina", "foto"].entries()) {
          await gallery.getByRole("tab").nth(position).click();
          const expectedFile = revisedPhoto
            ? `catalog-20261124/${index}/${["cover", "page", "holding"][position]}-${lang}.webp`
            : index === 38 && style === "cartoon" && role === "foto" && lang === "es"
            ? "cartoon-foto-amem-se-parity-es.png"
            : `${position === 0 ? "covers/" : ""}${style}-${role}-${slug}-v1-${lang}.webp`;
          await expect(image).toHaveAttribute("src", `/exemplos/${expectedFile}`);
          await image.evaluate(async el => { await (el as HTMLImageElement).decode(); await new Promise(requestAnimationFrame); });
          await expect.poll(() => image.evaluate(el => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
          const ratio = await image.evaluate(el => (el as HTMLImageElement).naturalWidth / (el as HTMLImageElement).naturalHeight);
          // A square product photo frames the 2:1 open book in these editions.
          const squarePagePhoto = (revisedPhoto && [62, 64].includes(index)) ||
            (style === "cartoon" && [0, 1, 2, 57].includes(index));
          expect(ratio).toBeCloseTo(position === 1 && !squarePagePhoto ? 2 : 1, 2);
          if (position === 0) {
            // The image canvas can extend beyond this frame to crop transparent
            // margins. Compare the displayed cover; cover-sizes also checks its pixels.
            const box = (await gallery.locator('.cat-book').boundingBox())!;
            expect(Math.abs(box.width - box.height)).toBeLessThan(1);
            if (expectedCoverWidth) expect(Math.abs(box.width - expectedCoverWidth)).toBeLessThan(1);
            expectedCoverWidth = box.width;
          } else {
            expect(await image.evaluate(el => getComputedStyle(el).objectFit)).toBe("contain");
          }
          expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
          if (position === 1) {
            for (const arrow of await gallery.locator(".cat-flip-nav").all()) {
              // Switching from the cover animates the arrow transform; measure the
              // current artwork and arrow together after the layout settles.
              await expect.poll(async () => {
                const bounds = (await image.boundingBox())!;
                const artworkBottom = bounds.y + (bounds.height + bounds.width / ratio) / 2;
                return (await arrow.boundingBox())!.y - artworkBottom;
              }).toBeGreaterThan(0);
            }
          }
          if (position === 1) await gallery.screenshot({ path: `test-results/${style}-${index}-${lang}-${width}-open.png` });
        }
        await gallery.getByRole("tab").first().click();
        await image.evaluate(async el => { await (el as HTMLImageElement).decode(); await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))); });
        if (lang === "pt") await page.screenshot({ path: `test-results/${style}-${index}-${width}-page.png`, fullPage: true });
        const personalize = page.getByTestId("landing-personalize");
        await expect(personalize).toHaveAttribute("href", new RegExp(`modelo=catalog-${style}-${index}`));
        await personalize.click();
        await expect(page.getByTestId("studio-selected-catalog-model")).toBeVisible();
        await expect(page).toHaveURL(new RegExp(`modelo=catalog-${style}-${index}`));
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
    });
  }
}
