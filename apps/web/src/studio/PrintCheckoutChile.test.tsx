import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api";
import type { PrintOrder } from "../types";
import { PrintCheckout } from "./PrintCheckout";
import { money } from "./purchaseCopy";

const brazil: PrintOrder = {
  id: "o1",
  project_id: "p1",
  code: "SR-1234",
  country: "BR",
  currency: "BRL",
  book_size: "M",
  cover_type: "soft",
  quantity: 1,
  status: "awaiting_payment",
  block_reason: null,
  book_price_cents: 22900,
  freight_options: [],
  freight_service_id: null,
  freight_service_name: null,
  freight_price_cents: null,
  freight_days: null,
  payment_status: "unpaid",
  amount_cents: null,
  tracking_code: null,
  label_error: null,
  checkout_available: true,
  checkout_url: null,
  items_price_cents: 22900,
  prices: {
    extra: { ebook: 2900, video: 10900, bundle: 11900 },
    digital: { ebook: 17700, video: 28900, bundle: 29900 },
  },
  recipient_name: "Ana",
  postal_code: "01310100",
  street: "Av Paulista",
  number: "1000",
  complement: "",
  district: "Bela Vista",
  city: "São Paulo",
  state: "SP",
};

const chile: PrintOrder = {
  ...brazil,
  country: "CL",
  currency: "CLP",
  book_price_cents: 88990,
  items_price_cents: 88990,
  prices: {
    extra: { ebook: 5990, video: 25990, bundle: 27990 },
    digital: { ebook: 41990, video: 66990, bundle: 68990 },
  },
  postal_code: "",
  street: "Av. Providencia",
  number: "1234",
  district: "Providencia",
  city: "Santiago",
  state: "RM",
};

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.removeItem("lang");
});

describe("venda no Chile", () => {
  it("formata pesos chilenos como no Chile e mantém o real igual", () => {
    expect(money(95990, "CLP")).toBe("$95.990");
    expect(money(5990, "CLP")).toBe("$5.990");
    expect(money(22900)).toBe(money(22900, "BRL"));
    expect(money(22900)).toMatch(/R\$\s?229,00/);
  });

  it("mostra o pedido do Chile em pesos, com envío gratis, região e pagamento à vista", async () => {
    localStorage.setItem("lang", "es");
    vi.spyOn(api, "printOrder").mockResolvedValue(chile);
    const checkout = vi
      .spyOn(api, "checkoutPrint")
      .mockResolvedValue({ ...chile, payment_status: "pending" });
    const user = userEvent.setup();
    render(<PrintCheckout projectId="p1" />);
    expect(await screen.findByTestId("print-country")).toHaveValue("CL");
    expect(screen.getAllByText("$88.990").length).toBeGreaterThan(0);
    expect(screen.getByText("Envío gratis")).toBeInTheDocument();
    expect(screen.getByText(/el libro físico, con envío gratis/)).toBeInTheDocument();
    expect(screen.queryByText("Cuotas")).not.toBeInTheDocument();
    expect(screen.queryByText(/R\$/)).not.toBeInTheDocument();
    const region = screen.getByTestId("delivery-region");
    expect(region).toHaveValue("RM");
    expect(within(region).getByRole("option", { name: "Metropolitana de Santiago" })).toBeInTheDocument();
    expect(screen.getByText("Comuna")).toBeInTheDocument();
    expect(screen.getByLabelText("Código postal (opcional)")).not.toBeRequired();
    await user.click(screen.getByRole("button", { name: "Continuar al pago" }));
    expect(checkout).toHaveBeenCalledWith("p1", 1);
  });

  it("troca o país para o Chile e limpa o endereço do Brasil", async () => {
    vi.spyOn(api, "printOrder").mockResolvedValue(brazil);
    const switched: PrintOrder = {
      ...chile,
      postal_code: null,
      street: null,
      number: null,
      district: null,
      city: null,
      state: null,
    };
    const setCountry = vi.spyOn(api, "setPrintCountry").mockResolvedValue(switched);
    const user = userEvent.setup();
    render(<PrintCheckout projectId="p1" />);
    expect(await screen.findByText("Parcelas")).toBeInTheDocument();
    expect(screen.getByText("Pela gráfica")).toBeInTheDocument();
    await user.selectOptions(screen.getByTestId("print-country"), "CL");
    expect(setCountry).toHaveBeenCalledWith("p1", "CL");
    expect(await screen.findByText("Grátis")).toBeInTheDocument();
    expect(screen.getByTestId("delivery-region")).toHaveValue("");
    expect(screen.getByLabelText("Rua")).toHaveValue("");
    expect(screen.getAllByText("$88.990").length).toBeGreaterThan(0);
    expect(screen.queryByText("Parcelas")).not.toBeInTheDocument();
  });
});
