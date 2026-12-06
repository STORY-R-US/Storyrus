import { describe, expect, it } from "vitest";
import { peopleNames } from "./photoPeople";

describe("peopleNames", () => {
  it("separa os nomes e tira o protagonista e as repetições", () => {
    expect(peopleNames(["Tata", "Meme e tata, Matteo; Vovó Lu"], "Matteo")).toEqual([
      "Tata",
      "Meme",
      "Vovó Lu",
    ]);
  });

  it("aceita y e and e devolve vazio sem nomes", () => {
    expect(peopleNames(["", "Mamá y Papá"], "Lia")).toEqual(["Mamá", "Papá"]);
    expect(peopleNames(["Mom and Dad"], "Lia")).toEqual(["Mom", "Dad"]);
    expect(peopleNames(["", "  "], "Lia")).toEqual([]);
  });
});
