import { expect, test } from "./fixtures";

for (const lang of ["pt", "en", "es"]) {
  for (const width of [390, 1440]) {
    test(`banner categories match their books in ${lang} at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      await page.addInitScript(value => localStorage.setItem("lang", value), lang);
      await page.goto("/");
      const mobile = width < 1321;
      if (mobile) {
        await page.getByTestId("landing-menu").click();
        await page.locator(".kmobile-cat-toggle").first().click();
      } else {
        await page.locator(".kcats .kcat-btn").first().hover();
      }
      const panel = mobile ? page.getByTestId("landing-site-menu") : page.locator("#cat-panel");
      const dinosaurs = panel.locator('a[href="/catalogo#aventuras-dinosaurs"]').first();
      if (mobile) await dinosaurs.locator("..").getByRole("button").click();
      else await dinosaurs.hover();
      const feats = mobile ? dinosaurs.locator("../..").locator(".kmobile-feats") : page.getByTestId("landing-cat-feats");
      const featuredDinosaurs = [18, 60, 69, 70];
      await expect(feats.locator(".kcat-feat")).toHaveCount(featuredDinosaurs.length);
      for (const id of featuredDinosaurs) await expect(feats.locator(`a[href="/livro/${id}"]`)).toBeVisible();
      await expect.poll(() => feats.locator("img").evaluateAll(images => images.every(img => (img as HTMLImageElement).naturalWidth > 0))).toBe(true);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (lang === "pt") await page.screenshot({ path: `test-results/banner-dinosaurs-${width}.png` });
      await dinosaurs.click();
      await expect(page.locator(".catalog-sub-title")).toHaveAttribute("id", "aventuras-dinosaurs");
      await expect(page.getByTestId("landing-catalog-card")).toHaveCount(4);
      await page.locator('a.cat-book-link[href="/livro/60"]').click();
      await expect(page.getByTestId("book-series-cover")).toBeVisible();

      // The Cartoon menu must neither advertise empty themes nor switch artwork style.
      await page.goto("/cartoon");
      if (mobile) {
        await page.getByTestId("landing-menu").click();
        await page.locator(".kmobile-cat-toggle").first().click();
      } else await page.locator(".kcats .kcat-btn").first().hover();
      const cartoonDinosaurs = panel.locator('a[href="/catalogo?modo=cartoon#aventuras-dinosaurs"]').first();
      await expect(cartoonDinosaurs).toBeVisible();
      if (mobile) await cartoonDinosaurs.locator("..").getByRole("button").click();
      else await cartoonDinosaurs.hover();
      const cartoonFeats = mobile ? cartoonDinosaurs.locator("../..").locator(".kmobile-feats") : page.getByTestId("landing-cat-feats");
      await expect(cartoonFeats.locator(".kcat-feat")).toHaveCount(featuredDinosaurs.length);
      for (const id of featuredDinosaurs) await expect(cartoonFeats.locator(`a[href="/livro/${id}?modo=cartoon"]`)).toBeVisible();
      const adventure = panel.locator('a[href="/catalogo?modo=cartoon#aventuras-adventure"]').first();
      await adventure.click();
      await expect(page.locator(".catalog-sub-title")).toHaveAttribute("id", "aventuras-adventure");
      const adventureBooks = [2, 10, 14, 25, 33, 34, 57];
      await expect(page.getByTestId("landing-catalog-card")).toHaveCount(adventureBooks.length);
      for (const id of adventureBooks) {
        await expect(page.locator(`a.cat-book-link[href="/livro/${id}?modo=cartoon"]`)).toBeVisible();
      }
      await expect(page.locator('a.cat-book-link[href="/livro/33?modo=cartoon"]')).toHaveAttribute("href", "/livro/33?modo=cartoon");
      await page.locator('a.cat-book-link[href="/livro/33?modo=cartoon"]').click();
      await expect(page.getByTestId("book-series-cover")).toBeVisible();
    });
  }
}

// O painel fechava assim que o mouse saía do botão na diagonal, antes de chegar aos temas.
for (const width of [1366, 1920]) {
  test(`books menu stays open on the way to a theme at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => localStorage.setItem("lang", "pt"));
    await page.goto("/");
    const button = page.locator(".kcats .kcat-btn").first();
    const panel = page.locator("#cat-panel");
    for (const theme of ["aventuras-adventure", "voce-e-eu-family_love", "ocasioes-birthday"]) {
      await page.mouse.move(2, 890);
      await expect(panel).toBeHidden();
      await button.hover();
      await expect(panel).toBeVisible();
      const from = (await button.boundingBox())!;
      const target = panel.locator(`a[href="/catalogo#${theme}"]`).first();
      const to = (await target.boundingBox())!;
      const start = { x: from.x + from.width / 2, y: from.y + from.height / 2 };
      const end = { x: to.x + to.width / 2, y: to.y + to.height / 2 };
      for (let step = 1; step <= 25; step++) {
        await page.mouse.move(start.x + (end.x - start.x) * step / 25, start.y + (end.y - start.y) * step / 25);
        expect(await panel.isVisible(), `${theme}, passo ${step}`).toBe(true);
      }
      await page.waitForTimeout(600);
      await expect(target).toBeVisible();
    }
  });
}
