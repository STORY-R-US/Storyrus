import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { existsSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { StyleTransition } from "./StyleTransition";

const publicFile = (src: string) => `public${src.slice(src.indexOf("/exemplos"))}`;

describe("uma foto, duas opções: Realista e Cartoon", () => {
  it.each([
    ["pt", "Uma Foto, Duas Opções", ["Foto Original", "Realista", "Cartoon"]],
    ["en", "One Photo, Two Options", ["Original Photo", "Realistic", "Cartoon"]],
    ["es", "Una Foto, Dos Opciones", ["Foto Original", "Realista", "Cartoon"]],
  ] as const)("mostra a foto e as duas opções na mesma fileira em %s", (lang, title, names) => {
    const { container } = render(<StyleTransition lang={lang} />);
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(title);
    const frames = [...container.querySelectorAll(".st-row > .st-frame")];
    expect(frames.map((frame) => frame.textContent)).toEqual([...names]);
    const files = frames.map((frame) => frame.querySelector("img")!.getAttribute("src")!);
    expect(files.map((file) => file.split("/").pop())).toEqual(["estilo-pai-foto.webp", "estilo-pai-realista.webp", "estilo-pai-cartoon.webp"]);
    for (const file of files) expect(existsSync(publicFile(file)), file).toBe(true);
  });

  it("abre de perto, fecha com Esc, no botão e fora da imagem, e devolve o foco", () => {
    render(<StyleTransition lang="pt" />);
    const frame = screen.getByRole("button", { name: "Ver de perto: Realista" });
    frame.focus();
    fireEvent.click(frame);
    expect(screen.getByRole("dialog", { name: "Realista" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Fechar" })).toHaveFocus();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(frame).toHaveFocus();
    fireEvent.click(frame);
    fireEvent.click(screen.getByRole("button", { name: "Fechar" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(frame);
    fireEvent.click(screen.getByTestId("landing-style-zoom"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("mostra a foto original de perto sem a linha de arrastar", () => {
    render(<StyleTransition lang="pt" />);
    fireEvent.click(screen.getByTestId("landing-style-foto"));
    const dialog = screen.getByRole("dialog", { name: "Foto Original" });
    expect(within(dialog).queryByRole("slider")).toBeNull();
    expect(dialog).not.toHaveTextContent("Arraste e compare");
  });

  it("de perto, Realista e Cartoon levam a Nossos Livros do estilo, menos no Estúdio", () => {
    const { rerender } = render(<StyleTransition lang="pt" />);
    fireEvent.click(screen.getByTestId("landing-style-realista"));
    expect(screen.getByRole("link", { name: "Ver Livros em Realista" })).toHaveAttribute("href", "/#catalogo");
    fireEvent.click(screen.getByRole("button", { name: "Fechar" }));
    fireEvent.click(screen.getByTestId("landing-style-cartoon"));
    expect(screen.getByRole("link", { name: "Ver Livros em Cartoon" })).toHaveAttribute("href", "/cartoon#catalogo");
    rerender(<StyleTransition lang="pt" books={false} />);
    expect(screen.queryByTestId("landing-style-books")).toBeNull();
  });

  it("de perto, deixa pausar, arrastar e depois volta a animar", () => {
    vi.useFakeTimers();
    try {
      render(<StyleTransition lang="pt" />);
      fireEvent.click(screen.getByTestId("landing-style-cartoon"));
      const dialog = screen.getByRole("dialog", { name: "Cartoon" });
      expect(dialog).toHaveTextContent("Arraste e compare");
      expect(dialog).toHaveClass("is-running");
      fireEvent.click(screen.getByRole("button", { name: "Pausar animação" }));
      expect(dialog).not.toHaveClass("is-running");
      fireEvent.click(screen.getByRole("button", { name: "Continuar animação" }));
      const range = screen.getByTestId("landing-style-cartoon-range");
      const media = range.parentElement as HTMLElement;
      fireEvent.change(range, { target: { value: "20" } });
      expect(media).toHaveClass("is-manual");
      expect(media.style.getPropertyValue("--pos")).toBe("20%");
      act(() => { vi.advanceTimersByTime(4100); });
      expect(media).not.toHaveClass("is-manual");
    } finally {
      vi.useRealTimers();
    }
  });
});
