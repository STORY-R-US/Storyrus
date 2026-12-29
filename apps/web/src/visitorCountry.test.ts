import { afterEach, describe, expect, it, vi } from "vitest";
import { countryFromNavigator, detectVisitorCountry } from "./visitorCountry";

afterEach(() => vi.unstubAllGlobals());

const answer = (text: string, ok = true) => vi.stubGlobal("fetch", vi.fn(async () => ({ ok, text: async () => text })));

describe("país de quem está no cadastro", () => {
  it("usa o país do IP", async () => {
    answer("cl\n");
    await expect(detectVisitorCountry()).resolves.toBe("CL");
  });

  it("não chuta quando o país do IP não está na lista", async () => {
    answer("AQ");
    await expect(detectVisitorCountry()).resolves.toBeNull();
  });

  it("sem resposta do IP, usa a região do navegador", async () => {
    answer("RateLimited", false);
    vi.stubGlobal("navigator", { languages: ["es-419", "es-CL", "en-US"], language: "es-419" });
    await expect(detectVisitorCountry()).resolves.toBe("CL");
  });

  it("idioma sem região não vira país", () => {
    expect(countryFromNavigator(["es", "es-419", "pt"])).toBeNull();
    expect(countryFromNavigator(["zh-Hans-CN"])).toBe("CN");
  });
});
