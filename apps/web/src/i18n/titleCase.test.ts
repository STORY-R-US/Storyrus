import { describe, expect, it } from "vitest";
import { clerkLocalization } from "../clerkCopy";
import { titleCase } from "./titleCase";

describe("títulos no estilo Passo a Passo", () => {
  it("mantém as palavrinhas de ligação em minúscula nos três idiomas", () => {
    expect(titleCase("passo a passo", "pt")).toBe("Passo a Passo");
    expect(titleCase("esqueceu a senha?", "pt")).toBe("Esqueceu a Senha?");
    expect(titleCase("step by step", "en")).toBe("Step by Step");
    expect(titleCase("¿olvidaste la contraseña?", "es")).toBe("¿Olvidaste la Contraseña?");
  });

  it("não mexe nos marcadores nem nas siglas", () => {
    expect(titleCase("entrar em {{applicationName}}", "pt")).toBe("Entrar em {{applicationName}}");
    expect(titleCase("código por SMS", "pt")).toBe("Código por SMS");
  });

  it("vale para a tela de entrar, sem mudar as explicações", () => {
    const pt = clerkLocalization("pt");
    expect(pt.formFieldLabel__confirmPassword).toBe("Confirmar Senha");
    expect(pt.formFieldInputPlaceholder__password).toBe("Digite sua senha");
    expect(clerkLocalization("es").signIn?.start?.titleCombined).toBe("Continuar en {{applicationName}}");
    expect(clerkLocalization("pt")).toBe(pt);
  });
});
