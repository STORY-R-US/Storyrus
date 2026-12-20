import { act, fireEvent, render, screen } from "@testing-library/react";
import { existsSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { StyleTransition } from "./StyleTransition";

describe("foto original, transição Realista e transição Cartoon", () => {
  it.each([["pt", "Foto original", "Realista"], ["en", "Original photo", "Realistic"], ["es", "Foto original", "Realista"]] as const)(
    "mostra os três cards na ordem em %s", (lang, photo, realista) => {
      const { container } = render(<StyleTransition lang={lang} />);
      expect([...container.querySelectorAll(".st-card h3")].map((title) => title.textContent)).toEqual([photo, realista, "Cartoon"]);
      for (const style of ["realista", "cartoon"]) {
        const files = [...screen.getByTestId(`landing-style-${style}`).querySelectorAll("img")].map((img) => img.getAttribute("src")!);
        expect(files).toEqual([expect.stringContaining(`estilo-cena-${style}.webp`), expect.stringContaining("estilo-foto.webp")]);
        for (const file of files) expect(existsSync(`public${file.slice(file.indexOf("/exemplos"))}`), file).toBe(true);
      }
    });

  it.each([["pt", "Arraste e compare"], ["en", "Drag and compare"], ["es", "Desliza y compara"]] as const)(
    "convida a arrastar embaixo dos cards em %s", (lang, invite) => {
      const { container } = render(<StyleTransition lang={lang} />);
      const note = screen.getByTestId("landing-style-note");
      expect(note.querySelector(".st-invite")).toHaveTextContent(invite);
      expect(container.querySelector(".st-grid")!.compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      expect(container.querySelector("#estilos .ksub")).toBeNull();
    });

  it("deixa pausar e continuar a animação", () => {
    render(<StyleTransition lang="pt" />);
    const [first] = screen.getAllByRole("button", { name: "Pausar animação" });
    fireEvent.click(first);
    expect(screen.getAllByRole("button", { name: "Continuar animação" })).toHaveLength(2);
    fireEvent.click(first);
    expect(screen.getAllByRole("button", { name: "Pausar animação" })).toHaveLength(2);
  });

  it("deixa arrastar só o card tocado e depois volta a animar", () => {
    vi.useFakeTimers();
    render(<StyleTransition lang="pt" />);
    const range = screen.getByTestId("landing-style-realista-range");
    const media = range.parentElement as HTMLElement;
    fireEvent.change(range, { target: { value: "20" } });
    expect(media).toHaveClass("is-manual");
    expect(media.style.getPropertyValue("--pos")).toBe("20%");
    expect(screen.getByTestId("landing-style-cartoon-range").parentElement).not.toHaveClass("is-manual");
    act(() => { vi.advanceTimersByTime(4100); });
    expect(media).not.toHaveClass("is-manual");
    vi.useRealTimers();
  });
});
