import { expect, test } from "./fixtures";

// 16/12/2026: a 375 px o botão de idioma cobria a ponta do logo.
test("no celular, logo, idiomas e botões não se encostam", async ({ page }) => {
  for (const path of ["/", "/cartoon", "/catalogo"]) {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(path);
    for (const lang of ["pt", "en", "es"]) {
      await page.getByTestId(`landing-lang-${lang}`).first().click();
      for (const width of [320, 344, 360, 361, 375, 390, 400, 401, 412, 430, 480, 600]) {
        await page.setViewportSize({ width, height: 844 });
        const header = await page.evaluate(() => {
          const visible = [...document.querySelectorAll<HTMLElement>("header img, header button, header a")]
            .filter((item) => !item.querySelector("img") && item.getBoundingClientRect().width > 0)
            .map((item) => item.getBoundingClientRect()).sort((a, b) => a.left - b.left);
          return { gap: Math.min(...visible.slice(1).map((box, index) => box.left - visible[index].right)),
            end: innerWidth - Math.max(...visible.map((box) => box.right)), count: visible.length };
        });
        const where = `${path} ${lang} ${width}px`;
        expect(header.count, where).toBeGreaterThanOrEqual(6);
        expect(header.gap, where).toBeGreaterThanOrEqual(0);
        expect(header.end, where).toBeGreaterThanOrEqual(0);
      }
    }
  }
});
