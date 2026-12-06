import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, setToken } from "./api";

describe("personagem extra: o nome vai na URL", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    setToken("test-token");
    fetchMock.mockReset();
    fetchMock.mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ asset_id: "a1" }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      String(input) === "/health"
        ? Promise.resolve(new Response(JSON.stringify({ status: "ok" }), { status: 200, headers: { "Content-Type": "application/json" } }))
        : fetchMock(input, init),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    setToken(null);
  });

  it("manda o nome da pessoa na query, que é onde a API lê (06/12/2026)", async () => {
    await api.uploadExtraCharacter("p1", new File(["x"], "tata.jpg", { type: "image/jpeg" }), "Tata Lú", true);
    const call = fetchMock.mock.calls.find(([url]) => String(url).includes("/v1/projects/p1/extra-character"));
    expect(call).toBeDefined();
    const url = new URL(String(call![0]), "https://storyrus.ai");
    expect(url.searchParams.get("name")).toBe("Tata Lú");
    expect((call![1] as RequestInit).method).toBe("POST");
  });
});
