import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { App } from "./App";
import { AD_CONSENT_KEY, resetAdMeasurementForTests, setAdConsent } from "./adMeasurement";
import { api, setToken } from "./api";
import { ProgressList, Studio } from "./Studio";
import type { Job } from "./types";
import { state } from "./test/server";

function renderApp(initial = "/app") {
  return render(
    <MemoryRouter initialEntries={[initial]}>
      <Routes>
        <Route path="/app" element={<App />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  state.isGuest = false;
  state.emailVerified = true;
  state.email = "ana@email.com";
  state.fullName = "Ana Souza";
  state.phone = "11999999999";
  state.postalCode = "01310100";
  state.street = "Av Paulista";
  state.number = "1000";
  state.complement = "Sala 1";
  state.district = "Bela Vista";
  state.city = "Sao Paulo";
  state.stateUf = "SP";
  state.credits = 10;
  setToken("test-token");
});

afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState({}, "", "/");
});

it("não reapresenta erro antigo de IA depois de uma nova prévia genérica concluída", async () => {
  const project = { id: "generic-ready", status: "EBOOK_READY", style: "cartoon", language: "pt-BR",
    story_text: null, ebook_url: null, video_url: null, created_at: "2026-10-30",
    test_mode: true, ai_generation_paused: true,
    book_profile: { version: 1, stage: "preview_ready", title: "Livro de teste", gender: "f", languages: ["pt-BR"], current_page: 0 } };
  vi.spyOn(api, "getProject").mockResolvedValue(project);
  vi.spyOn(api, "listJobs").mockResolvedValue([
    { ...ebookJob(), id: "old-story", type: "STORY", status: "FAILED", created_at: "2026-10-30T10:00:00Z", error: "OpenAI 429: insufficient_quota", result: {} },
    { ...ebookJob(), id: "new-preview", status: "DONE", created_at: "2026-10-30T11:00:00Z", error: null, result: { payload: { preview_chain: true } } },
  ]);
  vi.spyOn(api, "getAssets").mockResolvedValue({ character_url: null, realistic_url: null, extra_characters: [], page_images: [], ebook_url: null, video_url: null, narrated_video_url: null });
  window.history.replaceState({}, "", "/app?projeto=generic-ready");
  renderApp("/app?projeto=generic-ready");
  // O projeto é carregado depois da primeira tela; num PC ocupado leva mais de 1 s.
  expect(await screen.findByTestId("studio-test-mode", {}, { timeout: 5000 })).toBeInTheDocument();
  expect(screen.queryByTestId("studio-error-report")).not.toBeInTheDocument();
  expect(screen.queryByText(/insufficient_quota/)).not.toBeInTheDocument();
});

async function addCharacter(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(screen.getByTestId("studio-cast-add"));
  const names = screen.getAllByTestId("studio-cast-name");
  await user.type(names[names.length - 1], name);
}

async function openBook(_user: ReturnType<typeof userEvent.setup>) {
  expect(screen.queryByTestId("studio-client")).not.toBeInTheDocument();
  await screen.findByRole("checkbox", { name: /responsável legal/i });
}

function ebookJob(overrides: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    project_id: "p1",
    type: "EBOOK",
    status: "RUNNING",
    provider: null,
    cost_credits: 1,
    attempts: 1,
    error: null,
    created_at: "2026-01-01T00:00:00Z",
    result: { progress: { stage: "pages", done: 4, total: 11 } },
    ...overrides,
  };
}

describe("ProgressList", () => {
  it("mostra Ilustrando 4/11 no job EBOOK em andamento", () => {
    render(<ProgressList jobs={[ebookJob()]} />);
    expect(screen.getByText("Ilustrando 4/11")).toBeInTheDocument();
  });

  it("expõe progresso com role status e aria-live", () => {
    render(<ProgressList jobs={[ebookJob()]} />);
    const status = screen.getByRole("status", { name: /progresso das etapas/i });
    expect(status).toHaveAttribute("aria-live", "polite");
    expect(within(status).getByText("EBOOK")).toBeInTheDocument();
  });
});

describe("Studio — foto HEIC", () => {
  it("não cria o projeto quando a foto é HEIC", async () => {
    const user = userEvent.setup();
    const create = vi.spyOn(api, "createProject");
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["heic"], "foto.heic", { type: "image/heic" }),
    );
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByTestId("studio-generate-book"));

    expect(await screen.findByText(/foto heic/i)).toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();
    expect(screen.queryByTestId("studio-order-sent")).not.toBeInTheDocument();
  });
});

describe("Studio — dados da criança", () => {
  it("começa o nome com maiúscula e oculta roupa, jeito e gostos", async () => {
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    const name = screen.getByLabelText(/nome do protagonista/i);
    await user.type(name, "lila");
    expect(name).toHaveValue("Lila");
    expect(screen.queryByLabelText(/roupa na história/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/jeito da criança/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/o que ela gosta/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/é a roupa do livro, não a da foto/i)).not.toBeInTheDocument();
  });
});

describe("Studio — uma foto, duas opções", () => {
  it("aparece logo abaixo dos passos, antes do formulário", async () => {
    render(<Studio />);
    const section = await screen.findByTestId("landing-styles");
    expect(section.previousElementSibling).toHaveAttribute("id", "passo");
    expect(within(section).getByRole("heading", { name: "Uma Foto, Duas Opções" })).toBeInTheDocument();
  });
});

describe("Studio — gênero padrão", () => {
  it("abre com Feminino já acionado", async () => {
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    expect(screen.getByRole("button", { name: /^feminino$/i, pressed: true })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^masculino$/i, pressed: false })).toBeInTheDocument();
  });
});

describe("Studio — ordem dos campos", () => {
  it("sugere dedicatórias editáveis sem iniciar a criação ou consumir créditos", async () => {
    const create = vi.spyOn(api, "createProject");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    const dedication = screen.getByLabelText(/dedicatória/i);
    const suggest = screen.getByRole("button", { name: "Sugerir Dedicatória com IA" });

    await user.click(suggest);
    // Sem a IA, usa as sugestões prontas.
    await waitFor(() => expect((dedication as HTMLInputElement).value).toContain("Para Lila,"));
    const first = (dedication as HTMLInputElement).value;
    await user.click(screen.getByRole("button", { name: "Sugerir Dedicatória com IA" }));
    expect(dedication).not.toHaveValue(first);
    await user.clear(dedication);
    await user.type(dedication, "Uma dedicatória escrita por mim.");
    await user.type(screen.getByLabelText(/nome do protagonista/i), " Souza");
    expect(dedication).toHaveValue("Uma dedicatória escrita por mim.");
    const improve = vi.spyOn(api, "improveDedication").mockResolvedValue({ dedication: "Para Lila Souza, escrita com todo o meu amor." });
    await user.click(screen.getByRole("button", { name: "Melhorar Dedicatória" }));
    expect(improve).toHaveBeenCalledWith("Uma dedicatória escrita por mim.", "Lila Souza", "pt-BR");
    await waitFor(() => expect(dedication).toHaveValue("Para Lila Souza, escrita com todo o meu amor."));
    improve.mockRejectedValueOnce(new Error("502"));
    await user.clear(dedication);
    await user.type(dedication, "te amo");
    await user.click(screen.getByRole("button", { name: "Melhorar Dedicatória" }));
    await waitFor(() => expect((dedication as HTMLTextAreaElement).value).toMatch(/^Para Lila Souza: Te amo\. Com todo o amor/));
    expect(create).not.toHaveBeenCalled();
    expect(state.credits).toBe(10);
  });

  it("sugere dedicatórias com IA usando o tema e o título do livro", async () => {
    const suggest = vi.spyOn(api, "suggestDedications").mockResolvedValue({
      dedications: ["Para Lila, que voa entre as estrelas.", "Lila, brilhe sempre.", "Com amor, para Lila."],
    });
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Lila viaja pelas estrelas");
    await user.click(screen.getByRole("button", { name: "Sugerir Dedicatória com IA" }));
    const dedication = screen.getByLabelText(/dedicatória/i);
    await waitFor(() => expect(dedication).toHaveValue("Para Lila, que voa entre as estrelas."));
    expect(suggest).toHaveBeenCalledWith(expect.objectContaining({ name: "Lila", theme: "Lila viaja pelas estrelas" }));
    expect(within(screen.getByTestId("studio-dedication-options")).getAllByRole("button")).toHaveLength(3);
  });

  it("sugere títulos com IA a partir do tema", async () => {
    const suggest = vi.spyOn(api, "suggestStudioTitles").mockResolvedValue({
      titles: ["Lila e as estrelas", "A viagem de Lila", "Lila no céu", "Lila e a lua", "O voo de Lila"],
    });
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    const button = screen.getByTestId("studio-suggest-title");
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Lila viaja pelas estrelas");
    await user.click(button);
    const options = await screen.findByTestId("studio-title-options");
    expect(suggest).toHaveBeenCalledWith(expect.objectContaining({ theme: "Lila viaja pelas estrelas" }));
    await user.click(within(options).getByRole("button", { name: /A Viagem De Lila|A viagem de Lila/i }));
    expect((screen.getByLabelText(/título para a história desejada/i) as HTMLInputElement).value).toMatch(/viagem de lila/i);
    expect(screen.getByTestId("studio-generate-book")).toHaveTextContent("Gerar Prévia");
  });

  it("mostra 3 passos: protagonista, tema, título e dedicatória; fotos; especificações com resumo e gerar", async () => {

    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    const name = screen.getByLabelText(/nome do protagonista/i);
    const extras = screen.getByTestId("studio-cast-add");
    const dedication = screen.getByLabelText(/dedicatória/i);
    const title = screen.getByLabelText(/título para a história desejada/i);
    const theme = screen.getByLabelText(/insira o tema da sua história/i);
    const artStyle = screen.getByRole("group", { name: /estilo do livro/i });
    const photos = screen.getByTestId("studio-photo-drop");
    const generate = screen.getByTestId("studio-generate-book");

    const earlier = (a: Node, b: Node) =>
      Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);

    const summary = screen.getByTestId("studio-summary");

    expect(earlier(name, theme)).toBe(true);
    expect(earlier(theme, title)).toBe(true);
    expect(title.closest(".studio-step")).toBe(name.closest(".studio-step"));
    expect(theme.closest(".studio-step")).toBe(name.closest(".studio-step"));
    expect(dedication.closest(".studio-step")).toBe(name.closest(".studio-step"));
    expect(generate.closest(".studio-step")).toBe(artStyle.closest(".studio-step"));
    expect(document.querySelectorAll(".studio-step")).toHaveLength(3);
    expect(earlier(title, dedication)).toBe(true);
    expect(earlier(dedication, photos)).toBe(true);
    expect(earlier(photos, extras)).toBe(true);
    expect(earlier(extras, artStyle)).toBe(true);
    expect(earlier(artStyle, summary)).toBe(true);
    expect(earlier(summary, generate)).toBe(true);
    expect(screen.getByRole("link", { name: /^educativo$/i })).toHaveAttribute("href", "/catalogo#educativo");
  });
});

describe("Studio — avisos nos campos", () => {
  async function fillStory(user: ReturnType<typeof userEvent.setup>) {
    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["x"], "foto.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
  }

  it("marca cada campo vazio no próprio campo", async () => {
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.click(screen.getByTestId("studio-generate-book"));

    expect(
      screen.queryByText(/preencha nome, título, tema e idade antes de continuar/i),
    ).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-error-name")).toHaveTextContent(/preencha o nome/i);
    expect(screen.getByTestId("studio-error-age")).toHaveTextContent(/preencha a idade/i);
    expect(screen.queryByTestId("studio-error-title")).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-error-theme")).toHaveTextContent(/preencha o tema/i);
    expect(screen.getByTestId("studio-error-photo")).toHaveTextContent(/selecione a foto/i);
    expect(screen.getByTestId("studio-error-consent")).toHaveTextContent(/consentimento/i);
    expect(screen.getByLabelText(/nome do protagonista/i)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText(/título para a história desejada/i)).not.toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByTestId("studio-order-sent")).not.toBeInTheDocument();
  });

  it("gera o livro depois que os campos vazios são preenchidos", async () => {
    state.credits = 10;
    const create = vi.spyOn(api, "createProject");
    const preview = vi.spyOn(api, "startPreview");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.click(screen.getByTestId("studio-generate-book"));
    expect(screen.getByTestId("studio-error-name")).toBeInTheDocument();

    await fillStory(user);
    await user.click(screen.getByRole("button", { name: "Sugerir Dedicatória com IA" }));
    await waitFor(() => expect((screen.getByLabelText(/dedicatória/i) as HTMLInputElement).value).not.toBe(""));
    const dedication = (screen.getByLabelText(/dedicatória/i) as HTMLInputElement).value;
    expect(screen.queryByTestId("studio-error-name")).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-error-photo")).not.toBeInTheDocument();
    await user.click(screen.getByTestId("studio-generate-book"));

    expect(await screen.findByTestId("studio-order-sent")).toHaveTextContent(/projeto criado/i);
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ dedication }));
    expect(preview).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({ brief: expect.stringMatching(/Lila|estrelas|espaço/i) }),
    );
  });

  it("deixa o livro só em espanhol com o site em português", async () => {
    state.credits = 10;
    const create = vi.spyOn(api, "createProject");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    const languages = screen.getByRole("group", { name: "Idiomas do Livro" });
    const pt = within(languages).getByRole("button", { name: "Português" });
    const es = within(languages).getByRole("button", { name: "Español" });
    expect(pt).toHaveAttribute("aria-pressed", "true");
    expect(pt).toBeDisabled();
    await user.click(es);
    expect(pt).toBeEnabled();
    await user.click(pt);
    expect(pt).toHaveAttribute("aria-pressed", "false");
    expect(es).toHaveAttribute("aria-pressed", "true");
    expect(es).toBeDisabled();
    await fillStory(user);
    await user.click(screen.getByTestId("studio-generate-book"));
    expect(await screen.findByTestId("studio-order-sent")).toBeInTheDocument();
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ language: "es", languages: ["es"] }));
  });

  it("mantém gerar o livro disponível se o envio da foto falhar", async () => {
    state.credits = 10;
    vi.spyOn(api, "uploadPhoto").mockRejectedValue(new Error("500: falha no upload"));
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    await fillStory(user);
    await user.click(screen.getByTestId("studio-generate-book"));

    expect(await screen.findByText(/falha no upload/i)).toBeInTheDocument();
    expect(screen.getByTestId("studio-generate-book")).toBeEnabled();
    expect(screen.getByLabelText(/nome do protagonista/i)).toBeEnabled();
    expect(screen.queryByTestId("studio-order-sent")).not.toBeInTheDocument();
  });
});

describe("Studio — tema do banner", () => {
  it("preenche título e história e troca o nome do exemplo pelo da criança", async () => {
    window.history.replaceState(
      {},
      "",
      "/app?tema=princess&titulo=Emilia%20e%20os%20Primeiros%20Passos&historia=Primeiros%20passos%20no%20ballet&heroi=Emilia",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("Emilia e os Primeiros Passos");
    expect(screen.getByLabelText(/insira o tema da sua história/i)).toHaveValue("Primeiros passos no ballet");
    expect(screen.getByLabelText(/nome do protagonista/i)).toHaveValue("");
    expect(screen.getByLabelText(/^idade$/i)).toHaveValue(null);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lia");
    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("Lia e os Primeiros Passos");
    expect(screen.getByLabelText(/^idade$/i)).toHaveValue(null);
  });

  it("leva só o tema e deixa o nome do protagonista em branco", async () => {
    window.history.replaceState({}, "", "/app?tema=mothers_day&campos=tema&historia=Amor+de+m%C3%A3e");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByLabelText(/nome do protagonista/i)).toHaveValue("");
    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("");
    expect(screen.getByLabelText(/insira o tema da sua história/i)).toHaveValue("Amor de mãe");
  });

  it("abre o livro escolhido e pede só nome e idade", async () => {
    window.history.replaceState(
      {},
      "",
      "/app?tema=fathers_day&campos=nome&titulo=Papai%20her%C3%B3i&historia=Papai%20her%C3%B3i&tamanho=P&capa=soft&modo=cartoon&quem=pai&genero=m",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByTestId("studio-locked-theme")).toHaveTextContent(/tema/i);
    expect(screen.getByTestId("studio-locked-theme")).toHaveTextContent(/papai herói/i);
    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("Papai herói");
    expect(screen.queryByLabelText(/insira o tema da sua história/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/nome do pai/i)).toHaveValue("");
    expect(screen.getByLabelText(/idade do pai/i)).toHaveValue(null);
    expect(screen.getByRole("button", { name: /^masculino$/i, pressed: true })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /15 × 15 cm/i })).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-format")).toHaveTextContent("20 × 20 cm20 Páginas");
    // A capa é escolhida aqui (30/12); o preço continua no pedido.
    expect(screen.getByRole("button", { name: /^capa flexível$/i, pressed: true })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^capa dura$/i, pressed: false })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^cartoon$/i, pressed: true })).toBeInTheDocument();
    expect(screen.queryByLabelText(/^quantidade de livros$/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/selecionar foto do protagonista/i)).toBeInTheDocument();
    expect(screen.getByText(/quem são os personagens\?/i)).toBeInTheDocument();
    expect(screen.getByTestId("studio-photo-drop")).toHaveTextContent(/envie as fotos/i);
    expect(screen.getByTestId("studio-cast-add")).toBeInTheDocument();
  });

  it("manda o livro escolhido e os outros nomes no pedido, sem o bloco do dono", async () => {
    state.credits = 10;
    const upload = vi.spyOn(api, "uploadPhoto");
    window.history.replaceState(
      {},
      "",
      "/app?tema=fathers_day&campos=nome&titulo=Papai%20her%C3%B3i&historia=Papai%20her%C3%B3i&modo=cartoon&quem=pai&genero=m",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do pai/i), "Lia");
    await user.type(screen.getByLabelText(/idade do pai/i), "4");
    await addCharacter(user, "Vovó");
    await addCharacter(user, "Totó");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["x"], "foto.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));

    const sent = await screen.findByTestId("studio-order-sent");
    expect(sent).toHaveTextContent(/projeto criado/i);
    expect(screen.getByTestId("studio-preview-building")).toBeInTheDocument();
    expect(screen.queryByTestId("studio-generate-preview")).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-generate-story")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/nome do pai/i)).not.toBeInTheDocument();
    expect(upload).toHaveBeenCalledWith(
      expect.any(String),
      expect.any(File),
      expect.objectContaining({
        language: "pt-BR",
        themeLabel: "Papai herói",
        extraNames: "Vovó, Totó",
        gender: "m",
        subject: "pai",
        clientName: "Ana Souza",
        clientEmail: "ana@email.com",
        clientPhone: "11999999999",
        clientAddress: "Av Paulista, 1000, Sala 1, Bela Vista, Sao Paulo, SP, BR, 01310100",
        clientNotes: undefined,
      }),
    );
  });

  it("envia cada foto e só fecha o pedido na última", async () => {
    state.credits = 10;
    const upload = vi.spyOn(api, "uploadPhoto");
    window.history.replaceState({}, "", "/app");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(screen.getByTestId("studio-photo-input"), [
      new File(["a"], "frente.jpg", { type: "image/jpeg" }),
      new File(["b"], "sorriso.jpg", { type: "image/jpeg" }),
    ]);
    expect(screen.getByAltText("frente.jpg")).toBeInTheDocument();
    expect(screen.getByAltText("sorriso.jpg")).toBeInTheDocument();
    expect(screen.getAllByTestId("studio-cast-card")[0]).toHaveTextContent(/2 fotos/i);
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));

    await screen.findByTestId("studio-order-sent");
    expect(upload).toHaveBeenNthCalledWith(
      1,
      expect.any(String),
      expect.objectContaining({ name: "frente.jpg" }),
      expect.objectContaining({ finalize: false }),
    );
    expect(upload).toHaveBeenNthCalledWith(
      2,
      expect.any(String),
      expect.objectContaining({ name: "sorriso.jpg" }),
      expect.objectContaining({ finalize: true }),
    );
  });

  it("conta registrada vai direto ao livro", async () => {
    render(<Studio />);

    expect(await screen.findByRole("checkbox", { name: /responsável legal/i })).toBeInTheDocument();
    expect(screen.queryByTestId("studio-client")).not.toBeInTheDocument();
  });

  it("preenche um tema sem livro único e deixa os campos editáveis", async () => {
    window.history.replaceState({}, "", "/app?tema=sport");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    const title = screen.getByLabelText(/título para a história desejada/i);
    expect(title).toHaveValue("Uma História de Esporte");
    expect(screen.getByLabelText(/insira o tema da sua história/i)).toHaveValue(
      "Esporte: treino, coragem e superação, com a criança no centro da própria história.",
    );
    await user.clear(title);
    await user.type(title, "Lia no gol");
    expect(title).toHaveValue("Lia no gol");
  });

  it("pede o nome do pet e deixa trocar o gênero no livro da Maya", async () => {
    window.history.replaceState(
      {},
      "",
      "/app?tema=pets&campos=nome&titulo=Maya%2C%20Minha%20Cachorra&historia=Amizade&quem=pet&genero=f&heroi=Maya",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByLabelText(/nome do pet/i)).toHaveValue("");
    expect(screen.getByLabelText(/idade do pet/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/nome do protagonista/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^feminino$/i, pressed: true })).toBeInTheDocument();
    expect(screen.getByText(/quem são os personagens\?/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^masculino$/i }));
    expect(screen.getByRole("button", { name: /^masculino$/i, pressed: true })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/nome do pet/i), "Thor");
    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("Thor, Minha Cachorra");
    expect(screen.getByTestId("studio-locked-theme")).toHaveTextContent("Amizade");
  });

  it("pede a criança e o pet quando o livro tem os dois", async () => {
    window.history.replaceState(
      {},
      "",
      "/app?tema=pets&campos=nome&titulo=Lucas%20e%20seu%20amigo%20Theo&quem=crianca&genero=m&quem2=pet&genero2=m&heroi=Lucas&heroi2=Theo",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByLabelText(/nome do protagonista/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/nome do pet/i)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^masculino$/i, pressed: true })).toHaveLength(2);
  });

  it("troca o primo para prima quando a família escolhe feminino", async () => {
    window.history.replaceState(
      {},
      "",
      "/app?tema=family_love&campos=nome&titulo=Enzo%2C%20Meu%20Primo&quem=primo&genero=m&heroi=Enzo",
    );
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByLabelText(/nome do primo/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    expect(screen.getByLabelText(/nome da prima/i)).toBeInTheDocument();
  });
});

describe("Studio a11y", () => {
  it("marca fluxos principais com landmark, alert e tabs", async () => {
    state.credits = 10;
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "studio-main");
    expect(screen.getByRole("heading", { name: /crie a sua história/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/nome do protagonista/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/título para a história desejada/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/insira o tema da sua história/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/selecionar foto do protagonista/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    const fileInput = screen.getByTestId("studio-photo-input");
    await user.upload(fileInput, new File(["x"], "foto.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));

    const sent = await screen.findByTestId("studio-order-sent");
    expect(sent).toHaveTextContent(/projeto criado/i);
    expect(screen.getByTestId("studio-preview-building")).toBeInTheDocument();
    expect(screen.queryByTestId("studio-generate-preview")).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-generate-story")).not.toBeInTheDocument();
  });
});

describe("Polling do estúdio", () => {
  it("não recria o interval a cada update de jobs", async () => {
    state.credits = 10;
    const spy = vi.spyOn(window, "setInterval");
    const user = userEvent.setup();
    renderApp("/app");
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(screen.getByTestId("studio-photo-input"), new File(["x"], "foto.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    const sent = await screen.findByTestId("studio-order-sent");
    expect(sent).toHaveTextContent(/projeto criado/i);
    expect(screen.getByTestId("studio-preview-building")).toBeInTheDocument();

    const pollTimers = spy.mock.calls.filter((c) => c[1] === 2500);
    expect(pollTimers.length).toBeLessThanOrEqual(2);
  }, 20000);
});

describe("Revisão do projeto", () => {
  it("mostra história, trio e formulário de alterações no exemplo pronto", async () => {
    window.history.replaceState({}, "", "/app?exemplo=dinosaurs");
    render(<Studio />);

    expect(await screen.findByTestId("studio-order-sent")).toHaveTextContent(/prévia pronta/i);
    expect(screen.getByRole("heading", { name: /prévia pronta/i })).toBeInTheDocument();
    expect(document.title).toBe("Story R Us - Prévia Pronta");
    expect(screen.queryByTestId("studio-preview-building")).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-story-result")).toBeInTheDocument();
    expect(screen.getByTestId("studio-story-text")).toHaveTextContent(/noé/i);
    expect(screen.getByTestId("studio-preview-trio")).toBeInTheDocument();
    expect(screen.getByTestId("studio-review-changes")).toBeInTheDocument();
    expect(screen.getByTestId("studio-review-title")).toBeDisabled();
    expect(screen.getByTestId("studio-review-theme")).toBeDisabled();
    expect(screen.getByTestId("studio-review-story")).toBeDisabled();
    expect(screen.getByTestId("studio-submit-changes")).toBeDisabled();
    expect(screen.queryByText(/crédito/i)).not.toBeInTheDocument();
  });
});

describe("Prévia automática", () => {
  it("dispara startPreview com brief ao gerar o livro", async () => {
    state.credits = 20;
    vi.stubEnv("VITE_META_PIXEL_ID", "123456789012345");
    setAdConsent("granted");
    const preview = vi.spyOn(api, "startPreview");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["x"], "foto.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    await screen.findByTestId("studio-order-sent");

    expect(preview).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({ brief: expect.stringMatching(/Lila|estrelas|espaço/i) }),
    );
    // A medição conta o pedido de prévia, sem o nome da criança nem o texto da história.
    await waitFor(() => expect(JSON.stringify(window.fbq?.queue)).toContain("Lead"));
    expect(JSON.stringify(window.fbq?.queue)).not.toMatch(/Lila|estrelas|espaço/i);
    resetAdMeasurementForTests();
    localStorage.removeItem(AD_CONSENT_KEY);
    vi.unstubAllEnvs();
    expect(screen.getByTestId("studio-preview-building")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /projeto criado/i })).toBeInTheDocument();
    expect(screen.getByTestId("studio-preview-eta")).toHaveTextContent(/previsão: cerca de \d/i);
    expect(screen.getByText(/esta tela atualiza sozinha/i)).toBeInTheDocument();
    const stepStates = ["AVATAR", "STORY", "EBOOK"].map((id) =>
      screen.getByTestId(`studio-preview-step-${id}`).getAttribute("data-step-state"),
    );
    expect(stepStates.filter((state) => state === "now" || state === "queued")).toHaveLength(1);
    expect(stepStates[0]).not.toBe("wait");
    expect(screen.getByTestId("studio-preview-elapsed")).toHaveTextContent(/já se passaram 0:0/i);
    expect(screen.queryByTestId("studio-preview-must-move")).not.toBeInTheDocument();
    expect(screen.getByText(/a foto vira o personagem ilustrado/i)).toBeInTheDocument();
    expect(document.title).toBe("Story R Us - Projeto Criado");
  });

  it("envia a foto do cartão de outro personagem com o nome dele", async () => {
    state.credits = 20;
    const upload = vi.spyOn(api, "uploadPhoto");
    const extra = vi.spyOn(api, "uploadExtraCharacter").mockResolvedValue({});
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await addCharacter(user, "Tata");
    await addCharacter(user, "Meme");
    await user.upload(screen.getByTestId("studio-photo-input"), new File(["a"], "lila.jpg", { type: "image/jpeg" }));
    await user.upload(screen.getAllByTestId("studio-cast-photo-input")[0], new File(["b"], "tata.jpg", { type: "image/jpeg" }));
    const cards = screen.getAllByTestId("studio-cast-card");
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveTextContent(/protagonista.*lila.*1 foto/i);
    expect(cards[1]).toHaveTextContent(/1 foto/i);
    expect(cards[2]).toHaveTextContent(/sem foto: o rosto será inventado/i);
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    await screen.findByTestId("studio-order-sent");

    expect(upload).toHaveBeenCalledTimes(1);
    expect((upload.mock.calls[0][1] as File).name).toBe("lila.jpg");
    expect(extra).toHaveBeenCalledTimes(1);
    expect(extra.mock.calls[0][1].name).toBe("tata.jpg");
    expect(extra.mock.calls[0][2]).toBe("Tata");
  });

  it("foto com várias pessoas: marca quem é quem com um toque e envia junto (09/12)", async () => {
    state.credits = 20;
    const upload = vi.spyOn(api, "uploadPhoto");
    const extra = vi.spyOn(api, "uploadExtraCharacter").mockResolvedValue({});
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    expect(screen.queryByTestId("studio-group-photo")).not.toBeInTheDocument();
    await addCharacter(user, "Tata");
    await user.upload(screen.getByTestId("studio-group-photo-input"), new File(["g"], "grupo.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));

    // Sem marcar ninguém, não deixa seguir.
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    expect(await screen.findByText(/toque em cada pessoa e diga quem é/i)).toBeInTheDocument();
    expect(upload).not.toHaveBeenCalled();

    const area = screen.getByTestId("studio-photo-tag-area");
    await user.click(area);
    await user.click(within(screen.getByTestId("studio-photo-tag-chooser")).getByRole("button", { name: "Lila" }));
    await user.click(area);
    await user.click(within(screen.getByTestId("studio-photo-tag-chooser")).getByRole("button", { name: "Tata" }));
    expect(screen.getByTestId("studio-photo-tagger")).toHaveTextContent("Marcados: Lila, Tata.");
    expect(screen.getAllByTestId("studio-cast-card")[1]).toHaveTextContent(/1 foto/);

    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    await screen.findByTestId("studio-order-sent");
    expect(upload).toHaveBeenCalledTimes(1);
    const people = (upload.mock.calls[0][2] as { people?: { name: string }[] }).people ?? [];
    expect(people.map((tag) => tag.name)).toEqual(["Lila", "Tata"]);
    expect(extra).not.toHaveBeenCalled();
  });

  it("pede ao menos uma foto do protagonista quando todas são de outra pessoa", async () => {
    state.credits = 20;
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await addCharacter(user, "Tata");
    await user.upload(
      screen.getByTestId("studio-cast-photo-input"),
      new File(["b"], "tata.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    expect(await screen.findByTestId("studio-error-photo")).toHaveTextContent(/selecione a foto/i);
    expect(screen.queryByTestId("studio-order-sent")).not.toBeInTheDocument();
  });

  it("cartão com foto e sem nome, ou com nome repetido, avisa no próprio cartão (30/12)", async () => {
    const create = vi.spyOn(api, "createProject");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(screen.getByTestId("studio-photo-input"), new File(["a"], "lila.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByTestId("studio-cast-add"));
    await user.upload(screen.getByTestId("studio-cast-photo-input"), new File(["b"], "tata.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    expect(await screen.findByTestId("studio-error-extraName")).toHaveTextContent(/escreva o nome/i);

    await user.type(screen.getByTestId("studio-cast-name"), "lila");
    expect(screen.getByTestId("studio-error-extraName")).toHaveTextContent(/já existe um personagem/i);
    await user.clear(screen.getByTestId("studio-cast-name"));
    await user.type(screen.getByTestId("studio-cast-name"), "Tata");
    expect(screen.queryByTestId("studio-error-extraName")).not.toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();
  });

  it("tirar o personagem tira as fotos dele, e o limite de fotos avisa (30/12)", async () => {
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    const files = (who: string, n: number) =>
      Array.from({ length: n }, (_, i) => new File([who], `${who}${i}.jpg`, { type: "image/jpeg" }));

    await user.upload(screen.getByTestId("studio-photo-input"), files("lila", 5));
    await addCharacter(user, "Tata");
    await user.upload(screen.getByTestId("studio-cast-photo-input"), files("tata", 4));
    expect(screen.getAllByTestId("studio-cast-card")[1]).toHaveTextContent(/3 fotos/);
    expect(screen.getByTestId("studio-photo-limit")).toHaveTextContent(/até 8 fotos/i);

    await user.click(screen.getByRole("button", { name: /tirar personagem: tata/i }));
    expect(screen.getAllByTestId("studio-cast-card")).toHaveLength(1);
    expect(screen.queryByAltText("tata0.jpg")).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-photo-limit")).not.toBeInTheDocument();
    await user.upload(screen.getByTestId("studio-photo-input"), files("outra", 3));
    expect(screen.getAllByTestId("studio-cast-card")[0]).toHaveTextContent(/8 fotos/);
  });

  it("manda no pedido a capa escolhida nas especificações (30/12)", async () => {
    state.credits = 10;
    const create = vi.spyOn(api, "createProject");
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);
    expect(screen.getByRole("heading", { name: /especificações do livro$/i })).toBeInTheDocument();
    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(screen.getByTestId("studio-photo-input"), new File(["a"], "lila.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByRole("button", { name: /^capa flexível$/i }));
    expect(screen.getByTestId("studio-summary")).toHaveTextContent(/capa flexível/i);
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    await screen.findByTestId("studio-order-sent");
    expect(create).toHaveBeenCalledWith(expect.objectContaining({ coverType: "soft" }));
  });

  it("mantém falha interna 500 em revisão sem pedir repetição", async () => {
    state.credits = 20;
    vi.spyOn(api, "startPreview").mockRejectedValue(new Error("500: Erro interno"));
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["x"], "foto.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));

    expect(await screen.findByTestId("studio-order-sent")).toBeInTheDocument();
    expect(await screen.findByTestId("studio-internal-review")).toBeInTheDocument();
    expect(screen.queryByText(/500: Erro interno/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-retry-preview")).not.toBeInTheDocument();
    expect(new URLSearchParams(window.location.search).get("projeto")).toBeTruthy();
    expect(new URLSearchParams(window.location.search).has("project")).toBe(false);
  });

  it("não oferece repetição quando o provedor não confirmou o resultado", async () => {
    const project = {
      id: "unknown-generation",
      status: "EBOOK_RUNNING",
      style: "cartoon",
      language: "pt-BR",
      story_text: null,
      ebook_url: null,
      video_url: null,
      created_at: "2026-11-11",
      book_profile: { version: 2, stage: "ficha", title: "Livro de teste", gender: "f", languages: ["pt-BR"], current_page: 0 },
    };
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([
      ebookJob({
        id: "unknown-job",
        status: "FAILED",
        error: "GENERATION_OUTCOME_UNKNOWN",
        result: {
          payload: { preview_chain: true },
          last_provider_error: { client_request_id: "client-request-123", outcome_unknown: true },
        },
      }),
    ]);
    vi.spyOn(api, "getAssets").mockResolvedValue({
      character_url: null,
      realistic_url: null,
      extra_characters: [],
      page_images: [],
      ebook_url: null,
      video_url: null,
      narrated_video_url: null,
    });
    window.history.replaceState({}, "", "/app?projeto=unknown-generation");

    renderApp("/app?projeto=unknown-generation");

    expect(await screen.findByTestId("studio-internal-review")).toBeInTheDocument();
    expect(screen.queryByText(/client-request-123/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/^GENERATION_OUTCOME_UNKNOWN$/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-retry-preview")).not.toBeInTheDocument();
  });

  it("reusa o mesmo projeto se o envio da foto falha", async () => {
    state.credits = 20;
    const create = vi.spyOn(api, "createProject");
    const upload = vi.spyOn(api, "uploadPhoto");
    upload.mockRejectedValueOnce(new Error("500: falha no envio"));
    const user = userEvent.setup();
    render(<Studio />);
    await openBook(user);

    await user.type(screen.getByLabelText(/nome do protagonista/i), "Lila");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.type(screen.getByLabelText(/título para a história desejada/i), "Lila e as estrelas");
    await user.type(screen.getByLabelText(/insira o tema da sua história/i), "Aventura no espaço");
    await user.upload(
      screen.getByTestId("studio-photo-input"),
      new File(["x"], "foto.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("button", { name: /^feminino$/i }));
    await user.click(screen.getByRole("checkbox", { name: /responsável legal/i }));
    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));

    expect(await screen.findByText(/falha no envio/i)).toBeInTheDocument();
    expect(screen.queryByTestId("studio-order-sent")).not.toBeInTheDocument();
    expect(create).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /gerar prévia/i }));
    expect(await screen.findByTestId("studio-order-sent")).toBeInTheDocument();
    expect(create).toHaveBeenCalledTimes(1);
    expect(upload).toHaveBeenCalledTimes(2);
  });

  it("MSW encadeia avatar → story → ebook e monta o trio (sem vídeo)", async () => {
    state.credits = 20;
    const p = {
      id: "proj-preview",
      status: "CREATED",
      style: "cartoon",
      story_text: null as string | null,
      ebook_url: null as string | null,
      video_url: null as string | null,
      narrated_video_url: null as string | null,
      cover_url: null as string | null,
      in_hand_url: null as string | null,
      page_image_url: null as string | null,
      character_approved_at: null as string | null,
      book_approved_at: null as string | null,
      print_requested_at: null as string | null,
      print_status: null as string | null,
      created_at: new Date().toISOString(),
    };
    state.projects.set(p.id, p);
    state.jobs.set(p.id, []);

    await api.startPreview(p.id, { brief: "aventura" });
    for (let i = 0; i < 8; i += 1) {
      await api.listJobs(p.id);
    }
    const jobs = await api.listJobs(p.id);
    expect(jobs.some((j) => j.type === "AVATAR" && j.status === "DONE")).toBe(true);
    expect(jobs.some((j) => j.type === "STORY" && j.status === "DONE")).toBe(true);
    expect(jobs.some((j) => j.type === "EBOOK" && j.status === "DONE")).toBe(true);
    expect(jobs.some((j) => j.type === "VIDEO")).toBe(false);
    const project = await api.getProject(p.id);
    expect(project.story_text).toMatch(/Pagina/i);
    expect(project.ebook_url).toBeTruthy();
    expect(project.character_approved_at).toBeTruthy();
    expect(project.book_approved_at).toBeTruthy();
    const assets = await api.getAssets(p.id);
    expect(assets.cover_url).toMatch(/cover/);
    expect(assets.page_images?.[0]).toMatch(/page1/);
    expect(assets.in_hand_url).toMatch(/in-hand/);
  });
});

describe("Studio — perfil específico do Catálogo", () => {
  it.each([false, true])("preserva o perfil e o título, inclusive após falha inicial: %s", async (failFirst) => {
    window.history.replaceState({}, "", "/app?modelo=catalog-realistic-0&tema=sport&campos=nome");
    const user = userEvent.setup();
    const preview = vi.spyOn(api, "startPreview");
    if (failFirst) preview.mockRejectedValueOnce(new Error("500: temporary preview failure"));
    render(<Studio />);
    await openBook(user);
    await user.type(screen.getByLabelText(/nome do protagonista/i), "João");
    expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("João, O Grande Goleiro Do Chile");
    await user.clear(screen.getByLabelText(/título para a história desejada/i));
    await user.type(screen.getByLabelText(/título para a história desejada/i), "João, goleiro do Palmeiras");
    const theme = screen.getByLabelText(/insira o tema da sua história/i);
    await user.clear(theme);
    await user.type(theme, "Aventura no espaço");
    await user.type(screen.getByLabelText(/^idade$/i), "5");
    await user.upload(screen.getByTestId("studio-photo-input"), new File(["x"], "foto.jpg", {type:"image/jpeg"}));
    await user.click(screen.getByRole("button", {name:/^masculino$/i}));
    await user.click(screen.getByRole("checkbox", {name:/responsável legal/i}));
    await user.click(screen.getByRole("button", {name:/gerar prévia/i}));
    await screen.findByTestId("studio-order-sent");
    if (failFirst) {
      await screen.findByTestId("studio-internal-review");
      expect(screen.queryByTestId("studio-retry-preview")).not.toBeInTheDocument();
      expect(preview).toHaveBeenCalledTimes(1);
    }
    expect(preview).toHaveBeenLastCalledWith(expect.any(String), expect.objectContaining({catalog_design_id:"catalog-realistic-0", draft_title:"João, goleiro do Palmeiras"}));
    expect(window.location.search).toContain("modelo=catalog-realistic-0");
  });
});


it("sai do modelo sem apagar os dados ainda não enviados", async () => {
  window.history.replaceState({}, "", "/app?modelo=catalog-realistic-0&campos=nome");
  const user = userEvent.setup();
  const preview = vi.spyOn(api, "startPreview");
  render(<Studio />);
  await openBook(user);
  await user.type(screen.getByLabelText(/nome do protagonista/i), "Lia");
  const title = screen.getByLabelText(/título para a história desejada/i);
  await user.clear(title);
  await user.type(title, "Lia, goleira do Palmeiras");
  await user.click(screen.getByTestId("studio-leave-catalog"));
  expect(screen.queryByTestId("studio-selected-catalog-model")).not.toBeInTheDocument();
  expect(title).toHaveValue("Lia, goleira do Palmeiras");
  await user.type(screen.getByLabelText(/nome do protagonista/i), " Maria");
  expect(title).toHaveValue("Lia, goleira do Palmeiras");
  expect(window.location.search).toBe("");
  expect(preview).not.toHaveBeenCalled();
});

it("desiste de um rascunho salvo sem carregar o modelo no próximo livro", async () => {
  const p = {id:"saved-catalog",status:"CREATED",style:"realistic",child_name:"João",language:"pt-BR",created_at:"2026-11-12",story_text:null,ebook_url:null,video_url:null,
    book_profile:{version:1,stage:"ficha",title:"João, goleiro do Palmeiras",gender:"m",languages:["pt-BR"],current_page:0,book_design:{id:"catalog-realistic-0",name:"Martin",style:"realistic",sources:{cover:"",page:"",holding:""}}}};
  vi.spyOn(api,"getProject").mockResolvedValue(p);
  vi.spyOn(api,"listJobs").mockResolvedValue([]);
  vi.spyOn(api,"getAssets").mockResolvedValue({character_url:null,realistic_url:null,extra_characters:[],page_images:[],ebook_url:null,video_url:null,narrated_video_url:null});
  const preview = vi.spyOn(api,"startPreview");
  window.history.replaceState({}, "", "/app?projeto=saved-catalog&modelo=catalog-realistic-0");
  const user=userEvent.setup();
  render(<Studio />);
  await screen.findByDisplayValue("João, goleiro do Palmeiras");
  await user.click(screen.getByTestId("studio-leave-catalog"));
  expect(screen.queryByTestId("studio-selected-catalog-model")).not.toBeInTheDocument();
  expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("");
  await user.type(screen.getByLabelText(/nome do protagonista/i),"Ana");
  expect(screen.getByLabelText(/título para a história desejada/i)).toHaveValue("");
  expect(window.location.search).toBe("");
  expect(preview).not.toHaveBeenCalled();
});
