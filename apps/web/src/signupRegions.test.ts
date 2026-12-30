import { describe, expect, it } from "vitest";
import { COUNTRY_GROUPS, defaultCountry, postalField, regionProfile, submitStreetNumber } from "./signupRegions";
import { formatPostal } from "./cepLookup";
import { formatPhone, phonePlaceholder } from "./phoneFormat";

describe("signupRegions", () => {
  it("escolhe país padrão por idioma (LATAM + EUA)", () => {
    expect(defaultCountry("pt")).toBe("BR");
    expect(defaultCountry("en")).toBe("US");
    expect(defaultCountry("es")).toBe("MX");
  });

  it("layout EUA esconde bairro e deixa apto opcional", () => {
    const us = regionProfile("US");
    expect(us.layout).toBe("us");
    expect(us.showDistrict).toBe(false);
    expect(us.numberRequired).toBe(false);
    expect(submitStreetNumber("US", "")).toBe("n/a");
    expect(submitStreetNumber("US", "4B")).toBe("4B");
  });

  it("todo país da lista tem exemplo de CEP e de telefone no próprio formato", () => {
    for (const { code } of COUNTRY_GROUPS.flatMap((group) => group.countries)) {
      const { postalPlaceholder } = regionProfile(code);
      expect(formatPostal(postalPlaceholder, code), code).toBe(postalPlaceholder);
      expect(postalPlaceholder.length, code).toBeLessThanOrEqual(postalField(code).maxLength);
      expect(phonePlaceholder(code), code).toMatch(/^\+[1-9]/);
      expect(formatPhone(phonePlaceholder(code), code), code).toBe(phonePlaceholder(code));
    }
  });

  it("Chile: código postal opcional, comuna e região obrigatórias", () => {
    expect(postalField("CL")).toMatchObject({ required: false, maxLength: 7, inputMode: "numeric" });
    expect(regionProfile("CL").districtRequired).toBe(true);
    expect(regionProfile("CL").stateOptions).toHaveLength(16);
    expect(postalField("BR")).toMatchObject({ required: true, minLength: 9, maxLength: 9 });
  });

  it("Brasil exige bairro e UF", () => {
    const br = regionProfile("BR");
    expect(br.districtRequired).toBe(true);
    expect(br.stateOptions?.some((o) => o.value === "SP")).toBe(true);
  });
});
