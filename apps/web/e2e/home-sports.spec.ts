import { expect, test } from "./fixtures";

for (const lang of ["pt", "en", "es"] as const) {
  for (const route of ["/", "/cartoon"]) {
    for (const width of [1280, 390]) {
      test(`sports third row ${route} ${lang} ${width}`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 });
        await page.addInitScript((value) => localStorage.setItem("lang", value), lang);
        await page.goto(route);
        const shelf = page.locator('#catalogo [data-shelf="esportes"]');
        await expect(shelf.locator("#shelf-esportes")).toHaveText({ pt: "Esportes", en: "Sports", es: "Deportes" }[lang], { timeout: 15000 });
        const links = page.locator("#catalogo .cat-book-link");
        await expect(links).toHaveCount(12);
        const suffix = route === "/cartoon" ? "?modo=cartoon" : "";
        expect(await links.evaluateAll((items) => items.slice(0, 9).map((item) => item.getAttribute("href"))))
          .toEqual([21, 30, 22, 20, 38, 47, 68, 4, 36].map((index) => `/livro/${index}${suffix}`));
        await shelf.scrollIntoViewIfNeeded();
        const images = shelf.locator(".cat-book img");
        await images.evaluateAll((items) => items.forEach((item) => (item as HTMLImageElement).loading = "eager"));
        await expect.poll(() => images.evaluateAll((items) => items.every((item) => (item as HTMLImageElement).naturalWidth > 0))).toBe(true);
        const boxes = await shelf.locator(".cat-book").evaluateAll((items) => items.map((item) => {
          const r = item.getBoundingClientRect(); return { width: r.width, height: r.height, top: r.top };
        }));
        expect(Math.max(...boxes.map((b) => b.width)) - Math.min(...boxes.map((b) => b.width))).toBeLessThan(2);
        expect(Math.max(...boxes.map((b) => b.height)) - Math.min(...boxes.map((b) => b.height))).toBeLessThan(2);
        if (width === 1280) expect(Math.max(...boxes.map((b) => b.top)) - Math.min(...boxes.map((b) => b.top))).toBeLessThan(2);
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        await shelf.screenshot({ path: `test-results/esportes-${route === "/" ? "realista" : "cartoon"}-${lang}-${width}.png` });
        if (width === 390) {
          const cristobal = shelf.locator(".cat-card").nth(1);
          await cristobal.scrollIntoViewIfNeeded();
          await cristobal.screenshot({ path: `test-results/cristobal-${route === "/" ? "realista" : "cartoon"}-${lang}-mobile.png` });
        }
        await shelf.locator(".cat-book-link").nth(1).click();
        await expect(page).toHaveURL(new RegExp(`/livro/4${suffix ? "\\?modo=cartoon" : ""}$`));
        await expect(page.getByTestId("book-series-cover")).toBeVisible();
        await expect(page.getByTestId("landing-personalize")).toHaveAttribute("href", /modelo(?:=|%3D)catalog-(realistic|cartoon)-4/);
      });
    }
  }
}
