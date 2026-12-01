import { test, expect } from "./fixtures";
import { TEST_SESSION_TOKEN } from "./session";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
const books = JSON.parse(readFileSync(resolve("src/catalogEducational20261130.json"), "utf8")) as {
  catalog_index: number; theme_id: string; locales: Record<"pt" | "en" | "es", { t: string }>;
}[];

for (const width of [390, 1440]) for (const lang of ["pt", "en", "es"] as const) {
  for (const style of ["realistic", "cartoon"] as const) {
    test(`educational catalog and all galleries ${style}/${lang}/${width}`, async ({ page }, testInfo) => {
      test.setTimeout(180_000);
      await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
      await page.addInitScript(({ lang, token }) => {
        localStorage.setItem("lang", lang);
        localStorage.setItem("storyrus_token", token);
      }, { lang, token: TEST_SESSION_TOKEN });
      const errors: string[] = [];
      page.on("pageerror", error => errors.push(error.message));
      const writes: string[] = [];
      await page.route("**/v1/**", route => {
        const request = route.request();
        const path = new URL(request.url()).pathname;
        if (request.method() !== "GET") {
          writes.push(path);
          return route.fulfill({ status: 405, json: { detail: "Read-only catalog test" } });
        }
        if (path.endsWith("/auth/me")) return route.fulfill({ json: {
          id: "educational-test", email: "catalog@example.test", full_name: "Ana",
          is_guest: false, email_verified: true, terms_accepted_at: "2026-11-30",
          adult_confirmed_at: "2026-11-30", phone: "11999999999", street: "Rua de Teste",
          number: "1", city: "São Paulo", postal_code: "01310100", state: "SP", country: "BR", credits: 10,
        } });
        if (path.endsWith("/credits")) return route.fulfill({ json: { credits: 10 } });
        if (path.endsWith("/voices")) return route.fulfill({ json: { items: [], custom_voice_available: false } });
        return route.fulfill({ json: [] });
      });
      await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, route => route.continue());
      const query = style === "cartoon" ? "?modo=cartoon" : "";
      await page.goto(`/catalogo${query}`);
      await expect(page.getByTestId("landing-catalog-card")).toHaveCount(138);
      const inventory = await page.locator(".cat-book-link").evaluateAll(items => items.map(item => Number(item.getAttribute("href")!.match(/livro\/(\d+)/)![1])));
      expect(new Set(inventory).size).toBe(138);
      for (const book of books) expect(inventory).toContain(book.catalog_index);
      const frames = await page.locator(".cat-book").evaluateAll(items => items.map(item => {
        const r = item.getBoundingClientRect(); return { w: r.width, h: r.height };
      }));
      for (const f of frames) {
        expect(Math.abs(f.w - f.h)).toBeLessThanOrEqual(1);
        expect(Math.abs(f.w - frames[0].w)).toBeLessThanOrEqual(1);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const groups = [...new Set(books.map(book => book.theme_id))];
      for (const group of groups) {
        await page.goto(`/catalogo${query}#educativo-${group}`);
        const matching = books.filter(book => book.theme_id === group);
        await expect(page.getByTestId("landing-catalog-card")).toHaveCount(matching.length + (group === "biblico" ? 3 : 0));
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
      await page.locator(".cat-book img").evaluateAll(items => items.forEach(item => { (item as HTMLImageElement).loading = "eager"; }));
      await expect.poll(() => page.locator(".cat-book img").evaluateAll(items => items.every(item => (item as HTMLImageElement).complete && (item as HTMLImageElement).naturalWidth > 0)), { timeout: 15_000 }).toBe(true);
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: testInfo.outputPath(`educational-${style}-${lang}-${width}.png`), fullPage: true });

      for (const book of books) {
        const index = book.catalog_index;
        await page.goto(`/livro/${index}${query}`);
        await expect(page.locator(".book-sheet h1")).toHaveText(book.locales[lang].t);
        const tabs = page.locator(".book-series [role=tab]");
        await expect(tabs).toHaveCount(3);
        for (const [position, role] of ["cover", "page", "holding"].entries()) {
          await tabs.nth(position).click();
          const image = page.locator(".book-series img");
          await expect(image).toHaveAttribute("src", `/exemplos/educational-illustrative-20261201/${index}/${style}/${role}-${lang}.webp`);
          await expect.poll(() => image.evaluate((item, role) => {
            const im = item as HTMLImageElement;
            return im.complete && im.naturalWidth === (role === "page" ? 1774 : 1254) && im.naturalHeight === (role === "page" ? 887 : 1254);
          }, role), { timeout: 15_000 }).toBe(true);
          expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        }
        const link = page.getByTestId("landing-personalize");
        await expect(link).toHaveAttribute("href", new RegExp(`modelo=catalog-${style}-${index}(?:&|$)`));
        if (index === 119 || index === 146) {
          await tabs.first().click();
          // Wait for the newly selected cover to decode before visual evidence.
          await page.locator(".book-series img").evaluate(image => (image as HTMLImageElement).decode());
          await page.screenshot({ path: testInfo.outputPath(`book-${index}-${style}-${lang}-${width}.png`), fullPage: true });
          await link.click();
          const selected = page.getByTestId("studio-selected-catalog-model");
          await expect(selected).toBeVisible({ timeout: 15_000 });
          await expect(selected.locator("strong").first()).toHaveText(book.locales[lang].t);
          await selected.locator(".catalog-book-design-samples summary").click();
          const examples = selected.locator(".catalog-book-design-trio img");
          await expect(examples).toHaveCount(3);
          for (const [i, role] of ["cover", "page", "holding"].entries()) {
            await expect(examples.nth(i)).toHaveAttribute("src", `/exemplos/educational-illustrative-20261201/${index}/${style}/${role}-${lang}.webp`);
          }
        }
      }
      expect(errors).toEqual([]);
      expect(writes).toEqual([]);
    });
  }
}
