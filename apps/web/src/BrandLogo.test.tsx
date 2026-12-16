import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { BrandLogo } from "./BrandLogo";

const src = () => screen.getByAltText("Story R Us").getAttribute("src");

describe("logo da marca", () => {
  afterEach(() => { cleanup(); document.documentElement.removeAttribute("data-theme"); });

  it.each(["pt", "en", "es"] as const)("usa o texto do idioma %s", (lang) => {
    render(<BrandLogo lang={lang} />);
    expect(src()).toContain(`logo-${lang}-escuro`);
  });

  it("acompanha a troca de tema", async () => {
    render(<BrandLogo lang="pt" />);
    await act(async () => { document.documentElement.setAttribute("data-theme", "light"); });
    expect(src()).toContain("logo-pt-claro");
    await act(async () => { document.documentElement.setAttribute("data-theme", "dark"); });
    expect(src()).toContain("logo-pt-escuro");
  });

  it("fica legível em cartão branco mesmo no tema escuro", () => {
    document.documentElement.setAttribute("data-theme", "dark");
    render(<BrandLogo lang="es" onWhite />);
    expect(src()).toContain("logo-es-claro");
  });

  it("tem a versão empilhada para celular", () => {
    const { container } = render(<BrandLogo compactBelow={700} />);
    const source = container.querySelector("source")!;
    expect(source).toHaveAttribute("media", "(max-width: 699px)");
    expect(source.getAttribute("srcset")).toContain("logo-compacto-escuro");
  });
});
