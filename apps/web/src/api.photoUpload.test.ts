import { afterEach, describe, expect, it, vi } from "vitest";
import { api, setToken } from "./api";

function okJson(url: unknown) {
  const body = String(url).endsWith("/health")
    ? { status: "ok" }
    : { asset_id: "a", storage_key: "k", upload_url: "", expires_in: 0 };
  return new Response(JSON.stringify(body), { status: 201, headers: { "Content-Type": "application/json" } });
}

function uploadCall(fetchMock: ReturnType<typeof vi.fn>) {
  return fetchMock.mock.calls.find((call) => !String(call[0]).endsWith("/health")) as unknown[];
}

describe("envio das fotos", () => {
  afterEach(() => {
    setToken(null);
    vi.unstubAllGlobals();
  });

  it("manda o nome do personagem extra na URL, que é onde a API lê (06/12)", async () => {
    const fetchMock = vi.fn(async (url: unknown) => okJson(url));
    vi.stubGlobal("fetch", fetchMock);
    setToken("e2e-token");
    await api.uploadExtraCharacter("p1", new File(["x"], "tata.jpg", { type: "image/jpeg" }), "Vovó Tata", true);
    const url = String(uploadCall(fetchMock)[0]);
    expect(url).toContain("/v1/projects/p1/extra-character?name=Vov%C3%B3%20Tata");
  });

  it("manda quem é quem da foto em grupo (09/12)", async () => {
    const fetchMock = vi.fn(async (url: unknown) => okJson(url));
    vi.stubGlobal("fetch", fetchMock);
    setToken("e2e-token");
    const people = [{ name: "Lila", x: 0.2, y: 0.4 }, { name: "Tata", x: 0.8, y: 0.4 }];
    await api.uploadPhoto("p1", new File(["x"], "grupo.jpg", { type: "image/jpeg" }), { people, guardianConsent: true });
    const body = uploadCall(fetchMock)[1] as RequestInit;
    expect(JSON.parse(String((body.body as FormData).get("people")))).toEqual(people);
  });
});
