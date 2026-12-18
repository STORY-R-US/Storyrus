import { useState } from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import type { JobAccepted, Project } from "../types";
import { MasterBookFlow, extraTitleOptions } from "./MasterBookFlow";
import type { StudioAssets } from "./assets";

const project: Project = { id: "master", status: "EBOOK_READY", style: "cartoon", language: "pt-BR",
  story_text: null, ebook_url: null, video_url: null, created_at: "2026-10-15",
  book_profile: { version: 1, stage: "preview_ready", title: "Lia e as estrelas", gender: "f",
    languages: ["pt-BR"], current_page: 0 } };
const assets: StudioAssets = { character_url: null, realistic_url: null, extra_characters: [],
  page_images: [], ebook_url: null, video_url: null, narrated_video_url: null,
  previews: ["03_LEITURA", "01_CAPA", "02_LIVRO_ABERTO"].map((role) => ({ role, language: "pt-BR", url: `/image/${role}`, filename: `${role}.png` })) };
const accepted: JobAccepted = { job_id: "job", status: "PENDING", type: "EBOOK", estimated_cost_credits: 0 };

afterEach(() => vi.restoreAllMocks());

it.each([
  ["pt", "Sua prévia está em revisão interna"],
  ["en", "Your preview is under internal review"],
  ["es", "Tu vista previa está en revisión interna"],
])("mantém uma reprovação visual na revisão interna em %s", (lang, heading) => {
  const previous = localStorage.getItem("lang");
  localStorage.setItem("lang", lang);
  try {
    const failed = {
      id: "review", project_id: project.id, type: "EBOOK", status: "FAILED",
      error: "BOOK_ART_REJECTED: diagnóstico interno", provider: null,
      attempts: 1, cost_credits: 0, created_at: project.created_at,
    } as const;
    render(<MasterBookFlow project={project} assets={assets} jobs={[failed]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-internal-review")).toHaveTextContent(heading);
    expect(screen.queryByText(/BOOK_ART_REJECTED|diagnóstico interno/)).not.toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  } finally {
    if (previous === null) localStorage.removeItem("lang");
    else localStorage.setItem("lang", previous);
  }
});

describe("Sugestão de título pelo tema", () => {
  it.each([
    ["pt", "André", "Andre No Computador", "Andre No Computador"],
    ["en", "Andre", "Andre At The Computer", "Andre At The Computer"],
    ["es", "André", "Andre En El Ordenador", "Andre En El Ordenador"],
    ["pt", "André", "Livro do André", "Andre e Andre no computador"],
  ] as const)("não repete o protagonista na opção 6 (%s)", (lang, name, title, theme) => {
    const options = extraTitleOptions(lang, name, title, theme);
    expect(options).toHaveLength(6);
    const normalized = options[5].normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
    expect(normalized.match(/andre/g)).toHaveLength(1);
  });

  it("as opções acompanham o assunto do título atual", () => {
    const options = extraTitleOptions("pt", "ANA CLARA", "ANA CLARA   DESENHAR E PINTAR", "");
    expect(options.slice(0, 5).every((option) => /desenhar e pintar/i.test(option))).toBe(true);
    expect(options[0]).toBe("Desenhar e Pintar com Ana Clara");
    expect(options).not.toContain("A Grande Aventura de Ana Clara");
    // Título sem o nome e sem tema: nada de opções genéricas, só a IA.
    expect(extraTitleOptions("pt", "Carlos", "Feliz dia das Mãe Regina", "")).toEqual([]);
  });

  it("mantém o tema quando ele já contém o nome uma vez", () => {
    expect(extraTitleOptions("pt", "André", "Uma história especial", "Andre no computador")[5])
      .toBe("Andre no computador");
    expect(extraTitleOptions("pt", "Ana", "Uma história especial", "Montanhas Annapurna")[5])
      .toBe("Ana e Montanhas Annapurna");
  });
});

describe("Studio approval stages", () => {
  it.each(["2026-11-05.1", "2026-11-05.2", "2026-11-05.3"])("mostra a história completa do trio editorial %s antes da cotação", async (version) => {
    const current = { ...project, book_profile: { ...project.book_profile!, editorial: { version, sha256: "policy" } },
      purchase_flow: { preview_ready_at: "2026-11-05", stage: "preview_ready" } };
    const story = vi.spyOn(api, "startStep").mockResolvedValue({ ...accepted, type: "STORY" });
    const approve = vi.spyOn(api, "approvePreview").mockResolvedValue(current);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getProject").mockResolvedValue(current);
    render(<MasterBookFlow project={current} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.queryByRole("button", { name: /Gostei, continuar com meu livro/i })).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-adjust-preview")).toBeInTheDocument();
    await userEvent.click(screen.getByTestId("studio-write-story"));
    await waitFor(() => expect(story).toHaveBeenCalledWith("master", "story"));
    expect(approve).not.toHaveBeenCalled();
  });
  it("só oferece a cotação depois que a história é aprovada", async () => {
    const current = { ...project, book_profile: { ...project.book_profile!, stage: "story_approved",
      editorial: { version: "2026-11-05.3", sha256: "policy" }, stories: { "pt-BR": "Título: Lia e as estrelas\n\nPágina 1:\nLia sorri." } },
      purchase_flow: { preview_ready_at: "2026-11-05", stage: "preview_ready" } };
    const approve = vi.spyOn(api, "approvePreview").mockResolvedValue(current);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getProject").mockResolvedValue(current);
    render(<MasterBookFlow project={current} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.queryByTestId("studio-write-story")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Gostei, continuar com meu livro/i }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("master"));
  });
  it("explica os dados da criança e salva o que o adulto escreve", async () => {
    const named = {
      ...project,
      child_name: "lila",
      child_age: 5,
      child_trait: "curiosidade",
      child_interest: "descobertas",
      book_profile: {
        ...project.book_profile!,
        costume: "roupa de aventura azul",
        trait: "curiosidade",
        interest: "descobertas",
      },
    };
    const save = vi.spyOn(api, "saveChildProfile").mockResolvedValue(named);
    vi.spyOn(api, "getProject").mockResolvedValue(named);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getAssets").mockResolvedValue(assets);
    render(<MasterBookFlow project={named} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} setAssets={vi.fn()} />);
    await userEvent.click(screen.getByText("Quer alterar o nome ou a idade?", { exact: true }));
    expect(screen.getByLabelText("Nome da criança")).toHaveValue("Lila");
    expect(screen.queryByLabelText(/roupa na história/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/jeito da criança/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/o que ela gosta/i)).not.toBeInTheDocument();
    expect(screen.queryByText("lila · 5")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Salvar dados da criança" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("master", {
      childName: "Lila",
      childAge: 5,
      costume: "roupa de aventura azul",
      trait: "curiosidade",
      interest: "descobertas",
    }));
  });

  it("aplica a pausa global a projetos comuns e impede reativar IA pela tela", async () => {
    render(<MasterBookFlow project={{ ...project, test_mode: true, ai_generation_paused: true }}
      assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-test-mode")).toHaveTextContent("sem chamadas à IA");
    expect(screen.queryByRole("button", { name: "Gerar versão real com IA" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sugerir 5 títulos com IA" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aprovar prévia e continuar o teste" })).toBeEnabled();
  });
  it("identifica a prévia genérica e aguarda a aprovação manual no teste sem IA", async () => {
    const testProject = { ...project, book_profile: { ...project.book_profile!, test_mode: true } };
    const story = vi.spyOn(api, "startStep").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(testProject);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={testProject} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-test-mode")).toHaveTextContent("sem chamadas à IA");
    expect(screen.queryByRole("button", { name: "Sugerir 5 títulos com IA" })).not.toBeInTheDocument();
    expect(story).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Aprovar prévia e continuar o teste" }));
    await waitFor(() => expect(story).toHaveBeenCalledWith("master", "story"));
  });
  it("interrompe o livro antigo de contingência antes de qualquer aprovação", async () => {
    const invalid = { ...project, book_profile: { ...project.book_profile!, stage: "book_ready", current_page: 16, credits_fallback: true },
      purchase_flow: { stage: "book_ready", full_book_ready_at: "2026-10-30" } };
    const retry = vi.spyOn(api, "retryRealPreview").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(invalid);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    const approve = vi.spyOn(api, "approveBook");
    render(<MasterBookFlow project={invalid} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-preview-recovery")).toBeInTheDocument();
    expect(screen.queryByTestId("purchase-flow")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aprovar livro" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Refazer prévia com IA" }));
    await waitFor(() => expect(retry).toHaveBeenCalledWith("master"));
    expect(approve).not.toHaveBeenCalled();
  });
  it("abre os ajustes depois da aprovação da história e envia o pedido de melhoria", async () => {
    const ready = { ...project, theme: "space", book_profile: { ...project.book_profile!, stage: "story_approved" } };
    const save = vi.spyOn(api, "savePreviewChanges").mockResolvedValue(accepted);
    const approve = vi.spyOn(api, "approvePreview");
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={ready} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Quero ajustar" }));
    expect(screen.getByRole("region", { name: "Ajustar minha prévia" })).toBeInTheDocument();
    const notes = screen.getByLabelText("O que você quer melhorar?");
    expect(notes).toHaveFocus();
    expect(screen.getByRole("button", { name: "Gostei, continuar com meu livro" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Aplicar ajuste" })).toBeDisabled();
    await userEvent.type(notes, "Mais estrelas na capa");
    await userEvent.click(screen.getByRole("button", { name: "Aplicar ajuste" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("master", {
      title: "Lia e as estrelas", theme_description: "space", photo_notes: "Mais estrelas na capa", story_text: "",
    }));
    expect(approve).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByRole("region", { name: "Ajustar minha prévia" })).not.toBeInTheDocument());
  });

  it("cancela os ajustes sem alterar o livro e libera a aprovação", async () => {
    const ready = { ...project, theme: "space", book_profile: { ...project.book_profile!, stage: "story_approved" } };
    const save = vi.spyOn(api, "savePreviewChanges");
    render(<MasterBookFlow project={ready} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Quero ajustar" }));
    await userEvent.type(screen.getByLabelText("O que você quer melhorar?"), "Mais luz");
    await userEvent.click(screen.getByRole("button", { name: "Cancelar ajustes" }));
    expect(screen.queryByRole("region", { name: "Ajustar minha prévia" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Gostei, continuar com meu livro" })).toBeEnabled();
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Quero ajustar" }));
    expect(screen.getByLabelText("O que você quer melhorar?")).toHaveValue("");
  });

  it("gera cinco títulos por IA e só altera a capa após confirmar a escolha", async () => {
    const titles = ["Lia na Lua", "Lia e o cometa", "Lia astronauta", "As estrelas de Lia", "Lia e o universo"];
    const suggest = vi.spyOn(api, "suggestPreviewTitles").mockResolvedValue({ titles });
    const save = vi.spyOn(api, "updatePreviewTitle").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Como deve ser o título? (opcional)"), "Mais aventura");
    await userEvent.click(screen.getByRole("button", { name: "Sugerir 5 títulos com IA" }));
    await screen.findByRole("list", { name: "Sugestões geradas pela IA" });
    expect(suggest).toHaveBeenCalledWith("master", "Mais aventura");
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Lia na Lua Escolher" }));
    expect(screen.getByTestId("studio-preview-title")).toHaveValue("Lia na Lua");
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByTestId("studio-title-save"));
    await waitFor(() => expect(save).toHaveBeenCalledWith("master", "Lia na Lua"));
  });

  it("avisa que o título escolhido só muda ao clicar em Atualizar título (09/12)", async () => {
    const titles = ["Lia na Lua", "Lia e o cometa", "Lia astronauta", "As estrelas de Lia", "Lia e o universo"];
    vi.spyOn(api, "suggestPreviewTitles").mockResolvedValue({ titles });
    const save = vi.spyOn(api, "updatePreviewTitle").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.queryByTestId("studio-title-pending")).not.toBeInTheDocument();
    expect(screen.getByTestId("studio-title-save")).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Sugerir 5 títulos com IA" }));
    await screen.findByRole("list", { name: "Sugestões geradas pela IA" });
    await userEvent.click(screen.getByRole("button", { name: "Lia e o cometa Escolher" }));
    expect(screen.getByTestId("studio-title-pending")).toHaveTextContent(
      /Você escolheu “Lia e o cometa”\. Para trocar, clique em Atualizar título\./,
    );
    expect(screen.getByTestId("studio-title-save")).toHaveClass("kbtn-primary");
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByTestId("studio-title-save-near"));
    await waitFor(() => expect(save).toHaveBeenCalledWith("master", "Lia e o cometa"));
  });

  it("exibe falha da IA e permite tentar novamente sem trocar o título", async () => {
    vi.spyOn(api, "suggestPreviewTitles").mockRejectedValue(new Error("IA indisponível"));
    const save = vi.spyOn(api, "updatePreviewTitle");
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Sugerir 5 títulos com IA" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("IA indisponível");
    expect(screen.getByRole("button", { name: "Sugerir 5 títulos com IA" })).toBeEnabled();
    expect(screen.getByTestId("studio-preview-title")).toHaveValue("Lia e as estrelas");
    expect(save).not.toHaveBeenCalled();
  });
  it("envia a correção de uma página para a IA", async () => {
    const ready = {
      ...project,
      story_text: "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu.",
      book_profile: {
        ...project.book_profile!,
        stage: "story_ready",
        stories: { "pt-BR": "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu." },
      },
    };
    const story = vi.spyOn(api, "startStep").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={ready} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Alterar" }));
    const note = screen.getByLabelText("O que devemos ajustar");
    expect(screen.queryByText(/não entra na página/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ajustar página" })).toBeDisabled();
    await userEvent.type(note, "Mais estrelas no céu");
    await userEvent.click(screen.getByRole("button", { name: "Ajustar página" }));
    await waitFor(() => expect(story).toHaveBeenCalledWith("master", "story", {
      page: 1, brief: "Mais estrelas no céu",
    }));
  });

  it("marca a página alterada e desfaz a alteração", async () => {
    const ready = {
      ...project,
      story_text: "Título: Lia e as estrelas\n\nPágina 1:\nLia acendeu estrelas.",
      book_profile: {
        ...project.book_profile!,
        stage: "story_ready",
        stories: { "pt-BR": "Título: Lia e as estrelas\n\nPágina 1:\nLia acendeu estrelas." },
        page_revisions: { "pt-BR": { "1": "Lia olhou o céu." } },
      },
    };
    const undo = vi.spyOn(api, "undoStoryPage").mockResolvedValue(ready);
    const cleared = {
      ...ready,
      book_profile: { ...ready.book_profile, page_revisions: {} },
    };
    vi.spyOn(api, "getProject").mockResolvedValue(cleared);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    function Harness() {
      const [current, setCurrent] = useState<Project>(ready);
      return (
        <MasterBookFlow
          project={current}
          assets={assets}
          jobs={[]}
          setProject={setCurrent}
          setJobs={vi.fn()}
        />
      );
    }
    render(<Harness />);
    expect(screen.getByText("Página alterada")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Desfazer alteração" }));
    await waitFor(() => expect(undo).toHaveBeenCalledWith("master", 1));
    await waitFor(() => expect(screen.queryByText("Página alterada")).not.toBeInTheDocument());
  });

  it("pede a aprovação da história antes da cotação", async () => {
    const ready = {
      ...project,
      story_text: "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu.",
      book_profile: {
        ...project.book_profile!,
        stage: "story_ready",
        stories: { "pt-BR": "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu." },
      },
    };
    const approve = vi.spyOn(api, "approveStory").mockResolvedValue(ready);
    const preview = vi.spyOn(api, "approvePreview").mockResolvedValue(ready);
    const avatar = vi.spyOn(api, "startStep").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={ready} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-master-story")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Gostei, continuar com meu livro" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sim, aprovo" }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("master"));
    // Um clique só: aprovar a história também aprova a prévia.
    await waitFor(() => expect(preview).toHaveBeenCalledWith("master"));
    expect(approve.mock.invocationCallOrder[0]).toBeLessThan(preview.mock.invocationCallOrder[0]);
    expect(avatar).not.toHaveBeenCalled();
  });

  it("abre a cotação depois que a história foi aprovada", async () => {
    const approved = {
      ...project,
      book_profile: { ...project.book_profile!, stage: "story_approved" },
    };
    const story = vi.spyOn(api, "startStep").mockResolvedValue(accepted);
    const approve = vi.spyOn(api, "approvePreview").mockResolvedValue(approved);
    vi.spyOn(api, "getProject").mockResolvedValue(approved);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={approved} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(story).not.toHaveBeenCalled();
    expect(screen.getByTestId("studio-story-review")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Revisão" })).toBeInTheDocument();
    expect(screen.getByText("Lia e as estrelas")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ir para o pedido" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("studio-child-profile")).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Resumo do pedido" })).not.toBeInTheDocument();
    const labels = screen.getAllByRole("figure").map((el) => el.textContent);
    expect(labels[0]).toContain("Capa");
    expect(labels[1]).toContain("Livro aberto");
    expect(labels[2]).toContain("Segurando o livro");
    await userEvent.click(screen.getByRole("button", { name: "Gostei, continuar com meu livro" }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith("master"));
    expect(story).not.toHaveBeenCalled();
  });

  it("abre o painel de mudar a imagem no lugar de baixar a imagem", async () => {
    const regenerate = vi.spyOn(api, "startPreview").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.queryByRole("link", { name: "Baixar imagem" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/O que você quer mudar/)).not.toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Mudar esta imagem" })[0]);
    expect(screen.getByTestId("studio-change-image")).toHaveTextContent("Mudar: Capa");
    const note = screen.getByLabelText(/O que você quer mudar/);
    expect(screen.getByRole("button", { name: "Refazer esta imagem" })).toBeDisabled();
    await userEvent.type(note, "Mais estrelas na capa");
    await userEvent.click(screen.getByRole("button", { name: "Refazer esta imagem" }));
    await waitFor(() => expect(regenerate).toHaveBeenCalledWith("master", {
      language: "pt-BR", image: "01_CAPA", adjustment: "Mais estrelas na capa",
    }));
  });

  it("coloca a opção escolhida no título e só salva ao confirmar", async () => {
    const save = vi.spyOn(api, "updatePreviewTitle").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getByText("Outras opções de título", { selector: "summary" }));
    expect(screen.getByRole("list", { name: "Outras opções de título" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "As estrelas com Lia Usar este título" }));
    expect(screen.getByTestId("studio-preview-title")).toHaveValue("As estrelas com Lia");
    expect(save).not.toHaveBeenCalled();
    await userEvent.click(screen.getByTestId("studio-title-save"));
    await waitFor(() => expect(save).toHaveBeenCalledWith("master", "As estrelas com Lia"));
  });

  it("não prende o cliente quando a história veio vazia", () => {
    const empty = { ...project, book_profile: { ...project.book_profile!, stories: { "pt-BR": "" } } };
    render(<MasterBookFlow project={empty} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.getByTestId("studio-write-story")).toBeInTheDocument();
    expect(screen.queryByTestId("studio-master-story")).not.toBeInTheDocument();
  });

  it("não mostra o ajuste solto da imagem na prévia pronta", () => {
    render(<MasterBookFlow project={project} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Gerar novamente" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Ajuste desta imagem")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Aplicar ajuste" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Mudar esta imagem" })).toHaveLength(3);
  });

  it("mostra as fotos do herói para tirar ou adicionar antes de refazer a imagem", async () => {
    const withPhotos: StudioAssets = { ...assets, photos: [{ id: "f1", url: "/foto/1" }, { id: "f2", url: "/foto/2" }] };
    const remove = vi.spyOn(api, "deletePhoto").mockResolvedValue(undefined);
    const upload = vi.spyOn(api, "uploadPhoto").mockResolvedValue({});
    vi.spyOn(api, "getAssets").mockResolvedValue({ ...withPhotos, photos: [{ id: "f2", url: "/foto/2" }] });
    const regenerate = vi.spyOn(api, "startPreview").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={withPhotos} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getAllByRole("button", { name: "Mudar esta imagem" })[1]);
    const photos = screen.getByTestId("studio-hero-photos");
    expect(photos.querySelectorAll("img")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Remover 1" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith("master", "f1"));
    await waitFor(() => expect(photos.querySelectorAll("img")).toHaveLength(1));
    expect(screen.getByRole("button", { name: "Remover 1" })).toBeDisabled();
    const input = screen.getByTestId("studio-hero-photo-input");
    expect(input).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/autorizo o uso destas fotos/));
    await userEvent.upload(input, new File(["x"], "rosto.jpg", { type: "image/jpeg" }));
    await waitFor(() => expect(upload).toHaveBeenCalledWith("master", expect.any(File), expect.objectContaining({ guardianConsent: true })));
    await userEvent.click(screen.getByRole("button", { name: "Refazer esta imagem" }));
    await waitFor(() => expect(regenerate).toHaveBeenCalledWith("master", expect.objectContaining({
      image: "02_LIVRO_ABERTO", adjustment: "Refaça o personagem usando as fotos atualizadas.",
    })));
  });

  it("queda da API ao enviar foto pede para tentar de novo, sem culpar a foto", async () => {
    const withPhotos: StudioAssets = { ...assets, photos: [{ id: "f1", url: "/foto/1" }] };
    const down = new Error("502: Bad Gateway");
    vi.spyOn(api, "uploadPhoto").mockRejectedValue(down);
    vi.spyOn(api, "getAssets").mockResolvedValue(withPhotos);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={withPhotos} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getAllByRole("button", { name: "Mudar esta imagem" })[0]);
    await userEvent.click(screen.getByLabelText(/autorizo o uso destas fotos/));
    await userEvent.upload(screen.getByTestId("studio-hero-photo-input"), new File(["x"], "rosto.jpg", { type: "image/jpeg" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Não deu para enviar agora. Tente de novo em instantes.");
    expect(screen.queryByText(/Envie JPG ou PNG/)).not.toBeInTheDocument();
  });

  it("foto recusada pela API continua com o aviso de formato", async () => {
    const withPhotos: StudioAssets = { ...assets, photos: [{ id: "f1", url: "/foto/1" }] };
    const bad = new Error("415: Formato inválido");
    vi.spyOn(api, "uploadPhoto").mockRejectedValue(bad);
    vi.spyOn(api, "getAssets").mockResolvedValue(withPhotos);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    render(<MasterBookFlow project={project} assets={withPhotos} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    await userEvent.click(screen.getAllByRole("button", { name: "Mudar esta imagem" })[0]);
    await userEvent.click(screen.getByLabelText(/autorizo o uso destas fotos/));
    await userEvent.upload(screen.getByTestId("studio-hero-photo-input"), new File(["x"], "rosto.jpg", { type: "image/jpeg" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível usar esta foto. Envie JPG ou PNG.");
  });

  it("atualiza o título da prévia e conserva a história", async () => {
    const ready = {
      ...project,
      story_text: "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu.",
      book_profile: {
        ...project.book_profile!,
        stage: "story_ready",
        stories: { "pt-BR": "Título: Lia e as estrelas\n\nPágina 1:\nLia olhou o céu." },
      },
    };
    const update = vi.spyOn(api, "updatePreviewTitle").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getAssets").mockResolvedValue(assets);
    render(<MasterBookFlow project={ready} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} setAssets={vi.fn()} />);
    const title = screen.getByLabelText("Título do livro");
    expect(title).toHaveValue("Lia e as estrelas");
    expect(screen.getByText("Lia olhou o céu.")).toBeInTheDocument();
    await userEvent.clear(title);
    await userEvent.type(title, "Lia e o mar");
    await userEvent.click(screen.getByTestId("studio-title-save"));
    await waitFor(() => expect(update).toHaveBeenCalledWith("master", "Lia e o mar"));
  });

  it("requires face approval before requesting the first page", async () => {
    const approve = vi.spyOn(api, "approveCharacter").mockResolvedValue(project);
    const page = vi.spyOn(api, "nextBookPage").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(project);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    const avatar = { ...project, book_profile: { ...project.book_profile!, stage: "avatar_ready" } };
    render(<MasterBookFlow project={avatar} assets={{ ...assets, character_url: "/avatar" }} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
    expect(page).not.toHaveBeenCalled();
    expect(screen.getByText("Este é o rosto?")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sim, aprovo" }));
    await waitFor(() => expect(page).toHaveBeenCalledWith("master"));
    expect(approve.mock.invocationCallOrder[0]).toBeLessThan(page.mock.invocationCallOrder[0]);
  });

  it("pede o que melhorar em cada página e o consentimento fica na aprovação", async () => {
    const ready = {
      ...project,
      book_profile: { ...project.book_profile!, stage: "book_ready", current_page: 1 },
      purchase_flow: { stage: "book_ready", preview_approved_at: "2026-10-15", full_book_ready_at: "2026-10-15" },
    };
    const redo = vi.spyOn(api, "nextBookPage").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getAssets").mockResolvedValue(assets);
    render(
      <MasterBookFlow
        project={ready}
        assets={{
          ...assets,
          page_versions: [{ role: "com_texto", language: "pt-BR", page: 1, url: "/p1.png", filename: "p1.png" }],
        }}
        jobs={[]}
        setProject={vi.fn()}
        setJobs={vi.fn()}
        setAssets={vi.fn()}
      />,
    );
    expect(screen.getByRole("heading", { name: "Páginas do livro" })).toBeInTheDocument();
    expect(screen.getByText(/não dá para voltar atrás/i)).toBeInTheDocument();
    const note = screen.getByLabelText("O que melhorar nesta página");
    await userEvent.type(note, "Mais luz na janela");
    await userEvent.click(screen.getByRole("button", { name: "Melhorar esta página" }));
    await waitFor(() => expect(redo).toHaveBeenCalledWith("master", {
      page: 1,
      adjustment: "Mais luz na janela",
    }));
  });

  it("troca o texto de uma página e refaz a capa com uma imagem (08/12/2026)", async () => {
    const ready = {
      ...project,
      book_profile: {
        ...project.book_profile!,
        stage: "book_ready",
        current_page: 2,
        dedication_page: 1,
        stories: { "pt-BR": "Título: Lia\n\nPágina 1:\nPara a Lia.\n\nPágina 2:\nLia olhou o céu." },
      },
      purchase_flow: { stage: "book_ready", preview_approved_at: "2026-10-15", full_book_ready_at: "2026-10-15" },
    };
    const text = vi.spyOn(api, "pageText").mockResolvedValue(accepted);
    const cover = vi.spyOn(api, "redoCover").mockResolvedValue(accepted);
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getAssets").mockResolvedValue(assets);
    render(
      <MasterBookFlow
        project={ready}
        assets={{
          ...assets,
          page_versions: [
            { role: "com_texto", language: "pt-BR", page: 1, url: "/p1.png", filename: "p1.png" },
            { role: "com_texto", language: "pt-BR", page: 2, url: "/p2.png", filename: "p2.png" },
          ],
        }}
        jobs={[]}
        setProject={vi.fn()}
        setJobs={vi.fn()}
        setAssets={vi.fn()}
      />,
    );
    const dedication = screen.getByTestId("master-dedication-page");
    const field = within(dedication).getByLabelText("Texto desta página");
    expect(field).toHaveValue("Para a Lia.");
    expect(within(dedication).getByText(/termine com uma linha começando com travessão/)).toBeInTheDocument();
    await userEvent.type(field, "\n— Matteo");
    await userEvent.click(within(dedication).getByRole("button", { name: "Trocar o texto" }));
    await waitFor(() => expect(text).toHaveBeenCalledWith("master", {
      page: 1,
      language: "pt-BR",
      text: "Para a Lia.\n— Matteo",
    }));

    const panel = screen.getByTestId("master-cover-redo");
    await userEvent.type(within(panel).getByLabelText("O que mudar na capa"), "Igual à imagem");
    const image = new File(["png"], "capa.png", { type: "image/png" });
    await userEvent.upload(within(panel).getByTestId("master-cover-image"), image);
    await waitFor(() => expect(within(panel).getByRole("button", { name: "Refazer capa" })).toBeEnabled());
    await new Promise((resolve) => setTimeout(resolve, 50));
    await userEvent.click(within(panel).getByRole("button", { name: "Refazer capa" }));
    await waitFor(() => expect(cover).toHaveBeenCalled());
    const body = cover.mock.calls[0][1];
    expect(body.adjustment).toBe("Igual à imagem");
    expect(body.composition).toMatch(/^data:image\/png;base64,/);
  });

  it("mostra a dedicatória na página 1 sem pedir melhoria de imagem", async () => {
    const ready = {
      ...project,
      book_profile: { ...project.book_profile!, stage: "book_ready", current_page: 2, dedication_page: 1 },
      purchase_flow: { stage: "book_ready", preview_approved_at: "2026-10-15", full_book_ready_at: "2026-10-15" },
    };
    vi.spyOn(api, "getProject").mockResolvedValue(ready);
    vi.spyOn(api, "listJobs").mockResolvedValue([]);
    vi.spyOn(api, "getAssets").mockResolvedValue(assets);
    render(
      <MasterBookFlow
        project={ready}
        assets={{
          ...assets,
          page_versions: [
            { role: "com_texto", language: "pt-BR", page: 1, url: "/p1.png", filename: "p1.png" },
            { role: "com_texto", language: "pt-BR", page: 2, url: "/p2.png", filename: "p2.png" },
          ],
        }}
        jobs={[]}
        setProject={vi.fn()}
        setJobs={vi.fn()}
        setAssets={vi.fn()}
      />,
    );
    const dedication = screen.getByTestId("master-dedication-page");
    expect(within(dedication).getByRole("heading", { name: "Página 1 · Dedicatória" })).toBeInTheDocument();
    expect(within(dedication).queryByLabelText("O que melhorar nesta página")).not.toBeInTheDocument();
    expect(screen.getAllByLabelText("O que melhorar nesta página")).toHaveLength(1);
  });
});


it("shows only the calibration cover and waits for explicit approval", async () => {
  const current = { ...project, book_profile: { ...project.book_profile!, stage: "cover_ready",
    editorial: { version: "2026-11-05.3", sha256: "policy" }, cover_calibration: { sha256: "abc123" } } };
  const start = vi.spyOn(api, "startPreview").mockResolvedValue(accepted);
  vi.spyOn(api, "listJobs").mockResolvedValue([]);
  vi.spyOn(api, "getProject").mockResolvedValue(current);
  render(<MasterBookFlow project={current} assets={assets} jobs={[]} setProject={vi.fn()} setJobs={vi.fn()} />);
  expect(start).not.toHaveBeenCalled();
  expect(screen.queryByRole("img", { name: /livro aberto/i })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /baixar 3/i })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Aprovar esta capa e gerar o restante da prévia" }));
  await waitFor(() => expect(start).toHaveBeenCalledWith("master", { approved_cover_sha256: "abc123" }));
});
