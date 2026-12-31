import { PhotoSteps } from "./Landing";
import { StyleTransition } from "./StyleTransition";
import { InternalReviewNotice } from "./studio/InternalReviewNotice";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { trackPreviewRequested } from "./adMeasurement";
import { api } from "./api";
import { PRIVACY_NOTICE } from "./privacyNotice";
import { StudioIntro } from "./studio/StudioIntro";
import { tidyTitleCase } from "./studio/titleCase";
import { ProjectJourney } from "./studio/ProjectJourney";
import { MediaReauthorization } from "./studio/MediaReauthorization";
import { siteTitle } from "./pageMeta";
import type { Job, Project } from "./types";
import { demoIdFromSearch, getDemoExample } from "./demoExample";
import { themePreset } from "./studioPreset";
import { catalogModel, unavailableCatalogCopy } from "./catalogModel";
import { CatalogDesignSamples } from "./studio/CatalogBookDesign";
import {
  ageLimit,
  castFromQuery,
  emptyCast,
  subjectCode,
  subjectCopy,
  type StudioGender,
  type StudioWho,
} from "./studioSubject";
import { BrandLogo } from "./BrandLogo";
import { SiteBackNav } from "./SiteBackNav";
import type { StudioAssets } from "./studio/assets";
import { PostPreviewFlow } from "./studio/PostPreviewFlow";
import { purchaseCopy } from "./studio/purchaseCopy";
import { PreviewTrio } from "./studio/PreviewTrio";
import { MasterBookFlow } from "./studio/MasterBookFlow";
import { PreviewCopyRecovery } from "./studio/PreviewCopyRecovery";
import { capitalizeChildName } from "./studio/childName";
import { generationError as formatGenerationError, uncertainGeneration, internalGenerationIssue, serviceUnavailable } from "./studio/generationError";
import { resumeWherePaused } from "./studio/resumeScroll";
import {
  masterPreviewEta,
  masterPreviewSteps,
  previewChainSteps,
  previewEtaMinutes,
  previewImageActivity,
  type MasterPreviewStepId,
  type PreviewStepId,
} from "./studio/previewSteps";
import { useStudioPolling } from "./studio/useStudioPolling";
import type { StudioCopy } from "./studio/i18n";
import {
  StudioLangProvider,
  useStudioI18n,
  useStudioLangState,
} from "./studio/useStudioI18n";
import "./landing.css";
import "./studio.css";

import { CastCards } from "./studio/CastCards";
import { castName, GROUP_PHOTO, HERO, MAX_OTHERS, peopleNames, type CastMember, type CastPhoto } from "./studio/photoPeople";
import { PhotoTagger, type PhotoTag } from "./studio/PhotoTagger";
export { ProgressList } from "./studio/ProgressList";

const PHOTO_LIMIT = 8;

const ORDER_HEADLINE = { pt: "Seu Pedido", en: "Your Order", es: "Tu Pedido" } as const;

function previewStepLabel(t: StudioCopy, id: PreviewStepId): string {
  if (id === "AVATAR") return t.previewStepCharacter;
  if (id === "STORY") return t.previewStepStory;
  return t.previewStepImages;
}

function previewStepHint(
  t: StudioCopy,
  id: PreviewStepId,
  imageActivity: ReturnType<typeof previewImageActivity> | null,
): string {
  if (id === "AVATAR") return t.previewStepCharacterHint;
  if (id === "STORY") return t.previewStepStoryHint;
  if (imageActivity === "cover") return t.previewImageCover;
  if (imageActivity === "page") return t.previewImagePage;
  if (imageActivity === "hand") return t.previewImageHand;
  if (imageActivity === "book") return t.previewImageBook;
  return t.previewStepImagesHint;
}

function masterStepLabel(t: StudioCopy, id: MasterPreviewStepId): string {
  if (id === "ficha") return t.previewFicha;
  if (id === "01_CAPA") return t.previewCover;
  if (id === "02_LIVRO_ABERTO") return t.previewOpenBook;
  return t.previewInHand;
}

function masterStepHint(t: StudioCopy, id: MasterPreviewStepId): string {
  if (id === "ficha") return t.previewFichaHint;
  if (id === "01_CAPA") return t.previewCoverHint;
  if (id === "02_LIVRO_ABERTO") return t.previewOpenHint;
  return t.previewInHandHint;
}

function previewStepStateLabel(t: StudioCopy, state: "wait" | "queued" | "now" | "done"): string {
  if (state === "done") return t.previewStepDone;
  if (state === "now") return t.previewStepNow;
  if (state === "queued") return t.previewStepQueued;
  return t.previewStepWait;
}

type StoryPageBlock = { kind: "title" | "page" | "body"; label: string; lines: string[] };

/** Collapse soft line-breaks into paragraphs so justified page text stays full-width. */
function verseLines(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((para) => para.replace(/\s*\n\s*/g, " ").replace(/\s+/g, " ").trim())
    .filter(Boolean);
}

/** Split story text into titled pages when markers like "Página 1:" / "Título:" exist. */
function parseStoryPages(text: string): StoryPageBlock[] {
  const trimmed = text.trim();
  if (!trimmed) return [];
  const parts = trimmed
    .split(/(?=(?:T[íi]tulo\s*:|P[aá]gina\s+\d+\s*:))/i)
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length <= 1 && !/^(?:T[íi]tulo\s*:|P[aá]gina\s+\d+\s*:)/i.test(trimmed)) {
    return [{ kind: "body", label: "", lines: verseLines(trimmed) }];
  }
  return parts.map((part) => {
    const titleMatch = part.match(/^T[íi]tulo\s*:\s*([\s\S]*)$/i);
    if (titleMatch) {
      return { kind: "title" as const, label: "Título", lines: verseLines(titleMatch[1]) };
    }
    const pageMatch = part.match(/^(P[aá]gina\s+\d+)\s*:\s*([\s\S]*)$/i);
    if (pageMatch) {
      return { kind: "page" as const, label: pageMatch[1], lines: verseLines(pageMatch[2]) };
    }
    return { kind: "body" as const, label: "", lines: verseLines(part) };
  });
}

function photoKey(file: File): string {
  return `${file.name}:${file.size}:${file.lastModified}`;
}

function previewUrl(file: File): string {
  if (typeof URL.createObjectURL !== "function") return "";
  return URL.createObjectURL(file);
}

function releasePreview(url: string) {
  if (url && typeof URL.revokeObjectURL === "function") URL.revokeObjectURL(url);
}

function imageFiles(list: Iterable<File>): File[] {
  return [...list].filter(
    (file) => file.type.startsWith("image/") || /\.(png|jpe?g|webp|gif|heic|heif)$/i.test(file.name),
  );
}

function unsupportedPhoto(file: File): boolean {
  const type = (file.type || "").toLowerCase();
  return type === "image/heic" || type === "image/heif" || /\.(heic|heif)$/i.test(file.name);
}

function oneLine(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function validEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

type FieldKey =
  | "name"
  | "age"
  | "title"
  | "theme"
  | "alsoName"
  | "gender"
  | "alsoGender"
  | "photo"
  | "extraName"
  | "consent"
  | "clientName"
  | "clientEmail"
  | "clientPhone"
  | "clientAddress";

const BOOK_FIELD_ORDER: FieldKey[] = [
  "name",
  "age",
  "gender",
  "alsoName",
  "alsoGender",
  "title",
  "theme",
  "photo",
  "extraName",
  "consent",
  "clientName",
  "clientEmail",
  "clientPhone",
  "clientAddress",
];

const CLIENT_FIELD_ORDER: FieldKey[] = ["clientName", "clientEmail", "clientPhone", "clientAddress"];

function focusMissingField(key: FieldKey) {
  const el = document.getElementById(`studio-field-${key}`);
  if (!el) return;
  if (typeof el.scrollIntoView === "function") {
    try {
      el.scrollIntoView({ block: "center" });
    } catch {
      /* jsdom */
    }
  }
  if (typeof el.focus === "function") {
    try {
      el.focus({ preventScroll: true });
    } catch {
      el.focus();
    }
  }
}

/* ---------------- ícones (SVG, sem emojis) ---------------- */
type IconProps = { className?: string };
const ICON_STROKE = 2.2;
const Svg = ({ className, children }: { className?: string; children: ReactNode }) => (
  <svg
    className={className}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth={ICON_STROKE}
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden
  >
    {children}
  </svg>
);
const IcSun = ({ className }: IconProps) => (
  <Svg className={className}>
    <circle cx="12" cy="12" r="4.2" />
    <path d="M12 2.5v2.4M12 19.1v2.4M4.6 4.6l1.7 1.7M17.7 17.7l1.7 1.7M2.5 12h2.4M19.1 12h2.4M4.6 19.4l1.7-1.7M17.7 6.3l1.7-1.7" />
  </Svg>
);
const IcMoon = ({ className }: IconProps) => (
  <Svg className={className}>
    <path d="M20 15A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 11z" />
  </Svg>
);


const FLOW = {
  pt: { educativo: "Educativo", size: "Tamanho Único", cover: "Capa", coverHint: "A capa vale para o livro impresso. O preço de cada uma aparece no pedido, e lá você ainda pode trocar.", format: "20 × 20 cm · 20 Páginas", pages: "20 Páginas", dados: "Dados do Protagonista", tema: "Tema", titulo: "Título", dedicatoria: "Dedicatória", resumo: "Resumo do Pedido", themeAsk: "Insira o tema da sua história para gerar o conteúdo:", titleAsk: "Título para a história desejada:", step: ["Quem Receberá o Protagonismo nesta História?", "Quem São os Personagens?", "Especificações do Livro", "Confira e Gere a Prévia"], sumHero: "Protagonista", sumSuggest: "Vamos Sugerir", sumPhotos: "Fotos" },
  en: { educativo: "Educational", size: "One Size", cover: "Cover", coverHint: "The cover is for the printed book. The price of each one is shown in the order, where you can still change it.", format: "20 × 20 cm · 20 Pages", pages: "20 Pages", dados: "Main Character", tema: "Theme", titulo: "Title", dedicatoria: "Dedication", resumo: "Order Summary", themeAsk: "Enter the theme of your story to generate the content:", titleAsk: "Title for the story you want:", step: ["Who Will Take the Lead in This Story?", "Who Are the Characters?", "Book Specifications", "Check and Generate the Preview"], sumHero: "Main Character", sumSuggest: "We Will Suggest One", sumPhotos: "Photos" },
  es: { educativo: "Educativo", size: "Tamaño Único", cover: "Tapa", coverHint: "La tapa es para el libro impreso. El precio de cada una aparece en el pedido, y allí todavía puedes cambiarla.", format: "20 × 20 cm · 20 Páginas", pages: "20 Páginas", dados: "Datos del Protagonista", tema: "Tema", titulo: "Título", dedicatoria: "Dedicatoria", resumo: "Resumen del Pedido", themeAsk: "Ingresa el tema de tu historia para generar el contenido:", titleAsk: "Título para la historia deseada:", step: ["¿Quién Tendrá el Protagonismo en Esta Historia?", "¿Quiénes Son los Personajes?", "Especificaciones del Libro", "Revisa y Genera la Vista Previa"], sumHero: "Protagonista", sumSuggest: "Te Sugerimos Uno", sumPhotos: "Fotos" },
} as const;

/** Passo das fotos: os personagens do livro, um cartão para cada um (30/12/2026). */
const PEOPLE = {
  pt: {
    lead: "Envie de 3 a 5 fotos nítidas de cada pessoa (com o rosto bem visível) para obter as ilustrações bem parecidas.",
    group: "Tem uma Foto com Várias Pessoas Juntas?",
    groupHint: "Envie aqui e toque em cada pessoa para dizer quem é.",
    groupDrop: "Enviar Foto em Grupo",
    errGroup: "Na foto com várias pessoas, toque em cada pessoa e diga quem é.",
    errName: "Escreva o nome deste personagem.",
    errSameName: "Já existe um personagem com este nome. Use outro nome ou um apelido.",
    limit: (n: number) => `Cabem até ${n} fotos no livro, somando todos os personagens. Para trocar, tire uma foto.`,
  },
  en: {
    lead: "Send 3 to 5 clear photos of each person (with the face clearly visible) to get illustrations that really look like them.",
    group: "Do You Have a Photo with Several People Together?",
    groupHint: "Send it here and tap each person to say who it is.",
    groupDrop: "Send Group Photo",
    errGroup: "In the photo with several people, tap each person and say who it is.",
    errName: "Write this character's name.",
    errSameName: "There is already a character with this name. Use another name or a nickname.",
    limit: (n: number) => `The book takes up to ${n} photos, counting all characters. To change one, remove a photo.`,
  },
  es: {
    lead: "Envía de 3 a 5 fotos nítidas de cada persona (con la cara bien visible) para obtener ilustraciones muy parecidas.",
    group: "¿Tienes una Foto con Varias Personas Juntas?",
    groupHint: "Envíala aquí y toca a cada persona para decir quién es.",
    groupDrop: "Enviar Foto en Grupo",
    errGroup: "En la foto con varias personas, toca a cada persona y di quién es.",
    errName: "Escribe el nombre de este personaje.",
    errSameName: "Ya hay un personaje con este nombre. Usa otro nombre o un apodo.",
    limit: (n: number) => `Caben hasta ${n} fotos en el libro, sumando todos los personajes. Para cambiar, quita una foto.`,
  },
} as const;

const AI_HELP = {
  pt: { titleAi: "Sugerir Título com IA", titleAiAgain: "Outras 5 Ideias", titleAiLoading: "A IA está pensando…", titleAiNeedTheme: "Escreva o tema acima para a IA sugerir um título.", titleAiFail: "Não deu para sugerir agora. Tente de novo ou escreva o título.", titleAiPick: "Toque num Título para Usar", use: "Usar", used: "Escolhido", dedicationAiFail: "Mostrando sugestões prontas porque a IA não respondeu agora." },
  en: { titleAi: "Suggest Title with AI", titleAiAgain: "5 More Ideas", titleAiLoading: "AI is thinking…", titleAiNeedTheme: "Write the theme above so AI can suggest a title.", titleAiFail: "Could not suggest right now. Try again or type a title.", titleAiPick: "Tap a Title to Use It", use: "Use", used: "Chosen", dedicationAiFail: "Showing ready-made ideas because AI did not answer right now." },
  es: { titleAi: "Sugerir Título con IA", titleAiAgain: "Otras 5 Ideas", titleAiLoading: "La IA está pensando…", titleAiNeedTheme: "Escribe el tema arriba para que la IA sugiera un título.", titleAiFail: "No se pudo sugerir ahora. Inténtalo de nuevo o escribe el título.", titleAiPick: "Toca un Título para Usarlo", use: "Usar", used: "Elegido", dedicationAiFail: "Mostrando ideas listas porque la IA no respondió ahora." },
} as const;

/** Melhora a dedicatória escrita pela família sem IA: arruma espaços, maiúscula e ponto, cita o nome e fecha com carinho. */
function polishDedication(text: string, name: string, lang: "pt" | "en" | "es"): string {
  let s = text.replace(/\s+/g, " ").trim();
  if (!s) return s;
  s = s.charAt(0).toUpperCase() + s.slice(1);
  if (!/[.!?…]$/.test(s)) s += ".";
  const who = name.trim();
  if (who && !s.toLowerCase().includes(who.toLowerCase())) s = `${lang === "en" ? "For" : "Para"} ${who}: ${s}`;
  const warm = lang === "en" ? /love/i : /amor/i;
  if (!warm.test(s)) s += lang === "en" ? " With all our love, today and always." : lang === "es" ? " Con todo nuestro amor, hoy y siempre." : " Com todo o amor, hoje e sempre.";
  return s.slice(0, 200);
}

export function Studio({ onLogout }: { onLogout?: () => void }) {
  const langState = useStudioLangState();
  return (
    <StudioLangProvider value={langState}>
      <StudioInner onLogout={onLogout} />
    </StudioLangProvider>
  );
}

function StudioInner({ onLogout }: { onLogout?: () => void }) {
  const { lang, setLang, t, langs } = useStudioI18n();
  const [accountKind, setAccountKind] = useState<"unknown" | "guest" | "account">("unknown");
  const [accountEmail, setAccountEmail] = useState("");
  const [accountName, setAccountName] = useState("");
  const [isOwner, setIsOwner] = useState(false);
  const [clientDone, setClientDone] = useState(false);
  const [project, setProject] = useState<Project | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [photos, setPhotos] = useState<CastPhoto[]>([]);
  const [photoLimitHit, setPhotoLimitHit] = useState(false);
  /** Foto com várias pessoas: quem é quem, marcado com um toque (09/12/2026). */
  const [photoTags, setPhotoTags] = useState<Record<string, PhotoTag[]>>({});
  const [childName, setChildName] = useState("");
  const [childAge, setChildAge] = useState<string>("");
  const [storyOutfit, setStoryOutfit] = useState("");
  const [childWay, setChildWay] = useState("");
  const [childLikes, setChildLikes] = useState("");
  const [bookTitle, setBookTitle] = useState("");
  const [bookLanguages, setBookLanguages] = useState<string[]>([]);
  // Idioma principal do livro: segue o idioma do site até a família escolher outro.
  const [bookPrimary, setBookPrimary] = useState<string | null>(null);
  const [themeText, setThemeText] = useState("");
  const [temaId, setTemaId] = useState("");
  const [onlyName, setOnlyName] = useState(false);
  const [selectedCatalogId, setSelectedCatalogId] = useState<string | null>(null);
  const [bookSize, setBookSize] = useState<"M" | "P">("M");
  const [coverType, setCoverType] = useState<"soft" | "hard">("hard");
  /** Personagens que a família adicionou no passo das fotos, cada um com seu cartão. */
  const [extras, setExtras] = useState<{ id: string; name: string }[]>([]);
  const extraSeq = useRef(0);
  const extraNames = extras.map((item) => castName(item.name)).filter(Boolean).join(", ");
  const [castWho, setCastWho] = useState<StudioWho>("child");
  const [gender, setGender] = useState<StudioGender | null>("f");
  const [alsoWho, setAlsoWho] = useState<StudioWho | null>(null);
  const [alsoGender, setAlsoGender] = useState<StudioGender | null>(null);
  const [alsoName, setAlsoName] = useState("");
  const [askGender, setAskGender] = useState(true);
  const alsoHero = useRef<string | null>(null);
  const [orderSent, setOrderSent] = useState(false);
  const [artMode, setArtMode] = useState<"realista" | "cartoon">("realista");
  const [dedication, setDedication] = useState("");
  const [dedicationOptionsOpen, setDedicationOptionsOpen] = useState(false);
  const [improvingDedication, setImprovingDedication] = useState(false);
  const [dedicationIdeas, setDedicationIdeas] = useState<string[]>([]);
  const [dedicationAiFailed, setDedicationAiFailed] = useState(false);
  const [titleIdeas, setTitleIdeas] = useState<string[]>([]);
  const [titleIdeasLoading, setTitleIdeasLoading] = useState(false);
  const [titleIdeasError, setTitleIdeasError] = useState("");
  const [clientName, setClientName] = useState("");
  const [clientEmail, setClientEmail] = useState("");
  const [clientPhone, setClientPhone] = useState("");
  const [clientAddress, setClientAddress] = useState("");
  const [clientNotes, setClientNotes] = useState("");
  const [assets, setAssets] = useState<StudioAssets | null>(null);
  const [storyDraft, setStoryDraft] = useState("");
  const [photoNotes, setPhotoNotes] = useState("");
  const [changesSent, setChangesSent] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewDirty, setReviewDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState<Partial<Record<FieldKey, true>>>({});
  const [isDemo, setIsDemo] = useState(() => Boolean(demoIdFromSearch()));
  const titlePreset = useRef<{ hero: string; title: string } | null>(null);
  const titleTouched = useRef(false);
  const storyTouched = useRef(false);
  const presetApplied = useRef(false);
  const [mediaConsent, setMediaConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const startLock = useRef(false);
  const draftRef = useRef<{ project: Project; fingerprint: string; signature: string; uploaded: number; extras?: string[] } | null>(null);
  const [colorTheme, setColorTheme] = useState<"light" | "dark">(() => {
    try {
      const s = localStorage.getItem("theme");
      if (s === "light" || s === "dark") return s;
    } catch {
      /* ignore */
    }
    return "dark";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", colorTheme);
  }, [colorTheme]);

  useEffect(() => {
    if (!isDemo) return;
    const demo = getDemoExample(lang);
    setChildName(demo.childName);
    setChildAge(demo.childAge);
    setBookTitle(demo.bookTitle);
    setThemeText(demo.themeText);
    setDedication(demo.dedication);
    setProject(demo.project);
    setAssets(demo.assets);
    setStoryDraft(demo.project.story_text ?? "");
    setOrderSent(true);
    setJobs([]);
  }, [isDemo, lang]);

  useEffect(() => {
    if (isDemo) return;
    const q = new URLSearchParams(window.location.search);
    const id = q.get("projeto") || q.get("project");
    if (!id) return;
    let cancelled = false;
    let stopResume: (() => void) | undefined;
    setBusy(true);
    void Promise.all([api.getProject(id), api.getAssets(id), api.listJobs(id)]).then(([p, a, j]) => {
      if (cancelled) return;
      setProject(p); setAssets(a); setJobs(j);
      titleTouched.current = true;
      const previewStarted = j.some(
        (job) =>
          Boolean(job.result?.payload?.preview_chain),
      );
      setOrderSent(!(p.book_profile?.stage === "ficha" && !previewStarted));
      setBookTitle(p.purchase_flow?.title || p.book_profile?.title || p.story_text?.match(/^T[íi]tulo:\s*([^\n]+)/i)?.[1] || "");
      setThemeText(p.purchase_flow?.theme_description || p.theme || "");
      setStoryDraft(p.story_text || ""); setPhotoNotes(p.purchase_flow?.photo_notes || "");
      setChildName(p.child_name || ""); setChildAge(String(p.child_age ?? ""));
      setStoryOutfit(p.book_profile?.costume || "");
      if (p.book_profile?.book_design?.id?.startsWith("catalog-")) setSelectedCatalogId(p.book_profile.book_design.id);
      setChildWay(p.child_trait || p.book_profile?.trait || "");
      setChildLikes(p.child_interest || p.book_profile?.interest || "");
      if (p.book_profile?.gender === "f" || p.book_profile?.gender === "m") setGender(p.book_profile.gender);
      if (p.style === "cartoon") setArtMode("cartoon");
      if (p.style === "realistic") setArtMode("realista");
      setBookSize(p.book_size || "M"); setCoverType(p.cover_type || "soft");
      setReviewDirty(false);
      // Projeto reaberto (Meus pedidos, painel ou link): abre na parte onde a família parou.
      stopResume = resumeWherePaused();
    }).catch((e: Error) => { if (!cancelled) setError(e.message); })
      .finally(() => { if (!cancelled) setBusy(false); });
    return () => { cancelled = true; stopResume?.(); };
  }, [isDemo]);

  useEffect(() => {
    if (presetApplied.current || isDemo) return;
    const q = new URLSearchParams(window.location.search);
    const tema = q.get("tema");
    const requestedModel = q.get("modelo");
    const selectedModel = catalogModel(requestedModel);
    setSelectedCatalogId(requestedModel);
    const titulo = selectedModel?.titles[lang] || q.get("titulo");
    const historia = q.get("historia");
    const heroi = selectedModel?.example_names?.[lang] || selectedModel?.example_name || q.get("heroi");
    // O botão "Criar" no Cartoon abre o Estúdio já em Cartoon, sem modelo.
    if (!tema && !titulo && !historia) {
      if (q.get("modo") === "cartoon") setArtMode("cartoon");
      return;
    }
    presetApplied.current = true;
    if (tema) setTemaId(tema);
    // O 15 × 15 cm saiu do site: links antigos com tamanho=P abrem em 20 × 20 cm.
    setBookSize("M");
    const capa = (q.get("capa") || "").toLowerCase();
    if (capa === "soft" || capa === "hard") setCoverType(capa);
    if (q.get("modo") === "cartoon") setArtMode("cartoon");
    const onlyTheme = q.get("campos") === "tema" || q.get("campos") === "nome";
    if (q.get("campos") === "nome") setOnlyName(!requestedModel);
    if (selectedModel) setArtMode(selectedModel.style === "cartoon" ? "cartoon" : "realista");
    const cast = tema || titulo || historia ? castFromQuery(q) : emptyCast();
    setCastWho(cast.who);
    setGender(cast.gender ?? "f");
    setAlsoWho(cast.also?.who ?? null);
    setAlsoGender(cast.also?.gender ?? null);
    setAskGender(cast.askGender);
    alsoHero.current = cast.also?.hero ?? null;
    const fallback = tema ? themePreset(tema, lang) : null;
    const themeBody = historia || fallback?.theme || "";
    if (themeBody) setThemeText(themeBody);
    if (q.get("campos") === "nome" && titulo) {
      setBookTitle(titulo);
      if (heroi) titlePreset.current = { hero: heroi, title: titulo };
    }
    if (onlyTheme) return;
    const title = titulo || fallback?.title || "";
    if (title) setBookTitle(title);
    if (heroi && titulo) titlePreset.current = { hero: heroi, title: titulo };
  }, [isDemo, lang]);

  const refreshMe = useCallback(async () => {
    try {
      const me = await api.me();
      const registered = !me.is_guest && me.email_verified;
      setAccountKind(registered ? "account" : me.is_guest ? "guest" : "unknown");
      setAccountEmail(me.email);
      setAccountName(me.full_name?.trim() || "");
      setIsOwner(Boolean(me.is_admin || me.is_owner));
      if (registered) {
        const addressLine = [
          me.street,
          me.number,
          me.complement,
          me.district,
          me.city,
          me.state,
          me.country,
          me.postal_code,
        ]
          .map((p) => (p || "").trim())
          .filter(Boolean)
          .join(", ");
        if (me.full_name?.trim()) setClientName(me.full_name.trim());
        setClientEmail(me.email);
        if (me.phone?.trim()) setClientPhone(me.phone.trim());
        if (addressLine) setClientAddress(addressLine);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const getStoryBrief = useCallback(() => {
    const name = childName.trim();
    const title = bookTitle.trim();
    const theme = themeText.trim();
    const genderBit = gender === "f" ? "feminino" : gender === "m" ? "masculino" : "";
    const companion = alsoName.trim();
    const cm = bookSize === "P" ? "15×15 cm" : "20×20 cm";
    const look =
      selectedCatalogId ? `Padrão visual do exemplar selecionado do Catálogo: ${catalogModel(selectedCatalogId)?.titles[lang] || selectedCatalogId}. Preserve esse perfil; o tema escolhido pelo responsável define a história.` :
      artMode === "cartoon"
        ? "Estilo cartoon premium, traços desenhados, formas arredondadas, sem anime nem chibi."
        : "Realismo editorial premium no padrão Meu Pai, Meu Herói: rostos naturais, cabelo fio a fio, luz quente, cores luminosas equilibradas, cenário detalhado e íris na proporção da foto, sem cartoon ou aquarela.";
    const format = `Livro quadrado ${cm}, corte reto, página em sangria total, estrofe curta na faixa calma. ${look}`;
    if (lang === "en") {
      return (
        `Invent an original children's story. The book title must be: "${title}". ` +
        `Theme and ideas from the guardian: ${theme}. ` +
        (name ? `The hero's name is ${name}${genderBit ? ` (${genderBit})` : ""}. ` : "") +
        (companion ? `Also include ${companion}. ` : "") +
        format
      );
    }
    if (lang === "es") {
      return (
        `Inventa una historia infantil original. El título del libro debe ser: "${title}". ` +
        `Tema e ideas del responsable: ${theme}. ` +
        (name ? `El protagonista se llama ${name}${genderBit ? ` (${genderBit})` : ""}. ` : "") +
        (companion ? `También entra ${companion}. ` : "") +
        format
      );
    }
    return (
      `Invente uma história infantil original. O título do livro deve ser: "${title}". ` +
      `Tema e ideias do responsável: ${theme}. ` +
      (name ? `O protagonista se chama ${name}${genderBit ? ` e é do gênero ${genderBit}` : ""}. ` : "") +
      (companion ? `Também entra ${companion}. ` : "") +
      format
    );
  }, [alsoName, artMode, bookSize, bookTitle, childName, gender, lang, themeText, selectedCatalogId]);

  const previewChainActive = jobs.some(
    (j) =>
      (j.type === "AVATAR" || j.type === "STORY" || j.type === "EBOOK" || j.type === "VIDEO") &&
      (j.status === "PENDING" || j.status === "RUNNING") &&
      Boolean(j.result?.payload?.preview_chain),
  );
  const jobsByTime = [...jobs].sort((a, b) => a.created_at.localeCompare(b.created_at));
  const latestPreviewJob = [...jobsByTime].reverse().find(
    (j) =>
      (j.type === "AVATAR" || j.type === "STORY" || j.type === "EBOOK") &&
      Boolean(j.result?.payload?.preview_chain),
  );
  const previewFailedJob = latestPreviewJob?.status === "FAILED" ? latestPreviewJob : undefined;
  const latestByType = new Map<string, Job>();
  for (const job of jobsByTime) {
    if (!latestPreviewJob || job.created_at >= latestPreviewJob.created_at) latestByType.set(job.type, job);
  }
  const retiredAIError = (message?: string | null) => Boolean(project?.ai_generation_paused &&
    /openai|insufficient_quota|credit_balance_exhausted/i.test(message || ""));
  const openJobErrors = [...latestByType.values()].filter((job) => job.status === "FAILED" && job.error && !retiredAIError(job.error));
  const generationError = error || previewFailedJob?.error;
  const inputSafetyBlocked = /INPUT_SAFETY_BLOCKED/i.test(generationError || "");
  const providerSafetyBlocked = /moderation_block|content_policy_violation/i.test(generationError || "");
  const generationOutcomeUnknown = uncertainGeneration(generationError, previewFailedJob);
  const internalReview = internalGenerationIssue(generationError, previewFailedJob) || openJobErrors.some((job) => internalGenerationIssue(job.error, job));
  const noAutomaticRetry = inputSafetyBlocked || providerSafetyBlocked || generationOutcomeUnknown || internalReview;
  const userFacingError = (message?: string | null, job?: Job) =>
    formatGenerationError(t, message, job);
  const visibleGenerationError = retiredAIError(generationError) ? {
    pt: "Esta tentativa anterior foi interrompida. Agora o teste usa imagens genéricas, sem créditos. Clique em Tentar prévia de novo para continuar.",
    en: "This earlier attempt was interrupted. Tests now use generic images without credits. Click Retry preview to continue.",
    es: "Este intento anterior se interrumpió. Ahora las pruebas usan imágenes genéricas sin créditos. Pulsa Reintentar vista previa para continuar.",
  }[lang] : userFacingError(generationError, previewFailedJob);
  const previewReady = Boolean(
    project?.book_profile ? project.book_profile.stage !== "ficha" : project?.story_text?.trim() &&
      (assets?.cover_url || assets?.page_images?.[0] || assets?.in_hand_url),
  );
  const previewFailed = Boolean(previewFailedJob) && !previewChainActive;

  useStudioPolling({
    project,
    jobs,
    setProject,
    setJobs,
    setAssets,
    isDemo,
    keepWatching: orderSent && !isDemo && (internalReview || (!previewReady && !previewFailed && !error)),
  });

  useEffect(() => {
    if (!project?.story_text || storyTouched.current) return;
    setStoryDraft(project.story_text);
  }, [project?.story_text]);

  function clearMissing(key: FieldKey) {
    setMissing((cur) => {
      if (!cur[key]) return cur;
      const next = { ...cur };
      delete next[key];
      return next;
    });
  }

  function buyerInfo() {
    const signedIn = accountKind === "account";
    return {
      name: signedIn ? oneLine(accountName || clientName || accountEmail) : oneLine(clientName),
      email: signedIn ? oneLine(accountEmail || clientEmail) : oneLine(clientEmail),
      phone: oneLine(clientPhone),
      address: oneLine(clientAddress),
    };
  }

  function buyerGaps(target: Partial<Record<FieldKey, true>>) {
    const buyer = buyerInfo();
    if (!buyer.name) target.clientName = true;
    if (!validEmail(buyer.email)) target.clientEmail = true;
    if (!buyer.phone) target.clientPhone = true;
    if (!buyer.address) target.clientAddress = true;
  }

  function applyMissing(next: Partial<Record<FieldKey, true>>, order: FieldKey[]) {
    setMissing(next);
    const first = order.find((key) => next[key]);
    if (!first) return false;
    window.setTimeout(() => focusMissingField(first), 0);
    return true;
  }

  function formReady(agreed = mediaConsent) {
    if (isDemo) return false;
    if (selectedCatalogId && !catalogModel(selectedCatalogId)?.available) { setError(unavailableCatalogCopy(lang)); return false; }
    const next: Partial<Record<FieldKey, true>> = {};
    if (!childName.trim()) next.name = true;
    if (childAge.trim() === "") next.age = true;
    if (alsoWho && !alsoName.trim()) next.alsoName = true;
    if (!onlyName) {
      if (!themeText.trim()) next.theme = true;
    }
    if (askGender && !gender) next.gender = true;
    if (askGender && alsoWho && !alsoGender) next.alsoGender = true;
    buyerGaps(next);
    const serverHasPhoto =
      (assets?.photo_count ?? 0) > 0 && project?.book_profile?.stage === "ficha";
    if (!photos.some((item) => item.who === HERO || item.who === GROUP_PHOTO) && !serverHasPhoto) next.photo = true;
    if (extraNameError()) next.extraName = true;
    if (!agreed) next.consent = true;
    if (applyMissing(next, BOOK_FIELD_ORDER)) {
      setError(null);
      return false;
    }
    setError(null);
    return true;
  }

  async function start(agreed = mediaConsent) {
    if (startLock.current || busy) return;
    if (!formReady(agreed)) return;
    if (photos.some((item) => unsupportedPhoto(item.file))) {
      setError(t.errPhotoFormat);
      return;
    }
    const heroName = childName.trim();
    const everyone = [heroName, ...otherPeople].filter(Boolean);
    const tagsOf = (key: string) => (photoTags[key] ?? []).filter((tag) => everyone.includes(tag.name));
    // Fotos do protagonista e fotos com várias pessoas sobem como fotos principais;
    // na foto em grupo vai junto quem é quem (09/12/2026).
    const heroPhotos = photos
      .filter((item) => item.who === HERO || item.who === GROUP_PHOTO)
      .map((item) => ({ ...item, people: item.who === GROUP_PHOTO ? tagsOf(item.key) : undefined }));
    // As outras vão com o nome do personagem do cartão.
    const extraPhotos = photos.flatMap((item) => {
      const owner = cast.find((member) => member.id === item.who && !member.hero);
      return owner ? [{ ...item, who: castName(owner.name) }] : [];
    });
    if (heroPhotos.some((item) => item.people && item.people.length === 0)) {
      setError(PEOPLE[lang].errGroup);
      return;
    }
    const heroShown = heroPhotos.some((item) => !item.people || item.people.some((tag) => tag.name === heroName));
    if (photos.length > 0 && !heroShown) {
      setError(t.errPhotoHero(heroName || t.photoField));
      return;
    }
    const buyer = buyerInfo();
    const buyerNotes = oneLine(clientNotes);
    startLock.current = true;
    setBusy(true);
    setError(null);
    let accepted = false;
    try {
      const age = Number(childAge);
      const language = primaryLanguage;
      const themeLabel = (onlyName ? themeText || bookTitle : themeText || bookTitle).trim();
      const languages = [...new Set([language, ...bookLanguages])];
      const fingerprint = JSON.stringify({
        title: bookTitle,
        catalogModel: selectedCatalogId,
        gender,
        languages,
        themeDescription: themeText.trim() || bookTitle,
        characters: [extraNames, alsoName.trim()].filter(Boolean).join(", "),
        theme: temaId || themeText.trim(),
        childName,
        childTrait: childWay,
        childInterest: childLikes,
        costume: storyOutfit,
        dedication,
        childAge: Number.isNaN(age) ? null : age,
        style: artMode,
        bookSize,
        coverType,
        language,
      });
      const signature = photos.map((item) => `${item.file.name}:${item.file.size}:${item.file.lastModified}:${item.who}:${JSON.stringify(photoTags[item.key] ?? [])}`).join("|");
      const serverHasPhoto = (assets?.photo_count ?? 0) > 0 && project?.book_profile?.stage === "ficha";
      const draft = draftRef.current;
      const sameDraft =
        draft !== null &&
        draft.fingerprint === fingerprint &&
        draft.signature === signature;
      let p: Project | null = null;
      if (sameDraft && draft) {
        p = draft.project;
      } else if (serverHasPhoto && project && !previewChainActive) {
        p = project;
      } else if (project?.book_profile?.stage === "ficha" && !previewChainActive && (assets?.photo_count ?? 0) === 0 && photos.length > 0) {
        p = project;
        draftRef.current = { project, fingerprint, signature, uploaded: 0 };
      } else {
        p = await api.createProject({
          title: bookTitle,
          gender: gender ?? undefined,
          languages,
          themeDescription: themeText.trim() || bookTitle,
          characters: [extraNames, alsoName.trim()].filter(Boolean).join(", "),
          theme: temaId || themeText.trim(),
          childName,
          childTrait: childWay,
          childInterest: childLikes,
          costume: storyOutfit,
          dedication,
          childAge: Number.isNaN(age) ? undefined : age,
          style: artMode === "cartoon" ? "cartoon" : "realistic",
          bookSize,
          coverType,
          language,
        });
        draftRef.current = { project: p, fingerprint, signature, uploaded: 0 };
        window.history.replaceState({}, "", `/app?projeto=${encodeURIComponent(p.id)}${selectedCatalogId ? `&modelo=${encodeURIComponent(selectedCatalogId)}` : ""}`);
      }
      setMediaConsent(true);
      const uploadMeta = {
        guardianConsent: agreed,
        language,
        themeLabel,
        extraNames: extraNames,
        gender: gender ?? undefined,
        subject: subjectCode(castWho),
        alsoName: alsoName.trim() || undefined,
        alsoGender: alsoGender ?? undefined,
        alsoSubject: alsoWho ? subjectCode(alsoWho) : undefined,
        clientName: buyer.name,
        clientEmail: buyer.email,
        clientPhone: buyer.phone,
        clientAddress: buyer.address,
        clientNotes: buyerNotes || undefined,
      };
      const skipUpload = serverHasPhoto && heroPhotos.length === 0;
      if (skipUpload) await api.authorizeBookMedia(p.id, agreed);
      const uploaded = draftRef.current?.project.id === p.id ? draftRef.current.uploaded : 0;
      if (!skipUpload) {
        for (let i = uploaded; i < heroPhotos.length; i += 1) {
          await api.uploadPhoto(p.id, heroPhotos[i].file, {
            ...uploadMeta,
            people: heroPhotos[i].people,
            finalize: i === heroPhotos.length - 1,
          });
          if (draftRef.current?.project.id === p.id) draftRef.current.uploaded = i + 1;
        }
      }
      // Fotos de outra pessoa entram como personagem com nome e foto própria.
      for (const item of extraPhotos) {
        if (draftRef.current?.project.id === p.id && draftRef.current.extras?.includes(item.key)) continue;
        await api.uploadExtraCharacter(p.id, item.file, item.who, agreed);
        if (draftRef.current?.project.id === p.id) {
          draftRef.current.extras = [...(draftRef.current.extras ?? []), item.key];
        }
      }
      accepted = true;
      setProject(p);
      window.history.replaceState({}, "", `/app?projeto=${encodeURIComponent(p.id)}${selectedCatalogId ? `&modelo=${encodeURIComponent(selectedCatalogId)}` : ""}`);
      setJobs([]);
      setAssets(null);
      setOrderSent(true);
      setChangesSent(false);
      storyTouched.current = false;
      setPhotoNotes("");
      const brief = getStoryBrief().trim();
      await api.startPreview(p.id, {
        draft_title: bookTitle.trim() || undefined,
        brief: brief.slice(0, 2000) || undefined,
        catalog_design_id: selectedCatalogId || (p.book_profile?.version === 1 ? "auto" : undefined),
      });
      if (!p.test_mode && !p.book_profile?.test_mode) trackPreviewRequested(p.id);
      try {
        setJobs(await api.listJobs(p.id));
      } catch {
        // A prévia já foi aceita. O polling busca os jobs sem mostrar 500.
      }
    } catch (e) {
      const message = (e as Error).message;
      setError(serviceUnavailable(message) ? t.serviceUnavailable : message);
      if (!accepted) {
        window.setTimeout(() => {
          const el = document.getElementById("studio-form-error");
          if (el && typeof el.scrollIntoView === "function") {
            try {
              el.scrollIntoView({ block: "center" });
            } catch {
              /* jsdom */
            }
          }
        }, 0);
      }
    } finally {
      startLock.current = false;
      setBusy(false);
    }
  }

  // HTTP 500 ou job FAILED: não ficar preso em "montando sua prévia…".
  const showPreviewLoading =
    orderSent && !isDemo && !error && !previewFailed && (previewChainActive || !previewReady);
  const showPreviewRetry =
    orderSent && !isDemo && !previewReady && !previewChainActive && (Boolean(error) || previewFailed) && !noAutomaticRetry;
  const imageJob = [...jobs].reverse().find((job) => job.type === "EBOOK" && job.result?.payload?.preview_chain);
  const chainSteps = previewChainSteps(jobs);
  const masterSteps = project?.book_profile
    ? masterPreviewSteps(imageJob, previewChainActive)
    : null;
  const previewSteps = masterSteps ?? chainSteps;
  const imageActivity =
    chainSteps.find((step) => step.id === "EBOOK")?.state === "now"
      ? previewImageActivity(imageJob?.result?.progress?.done)
      : null;
  const imageProgress = imageJob?.result?.progress;
  const previewEta = masterSteps
    ? masterPreviewEta(masterSteps)
    : previewEtaMinutes(
        chainSteps,
        imageProgress && typeof imageProgress.done === "number" && typeof imageProgress.total === "number"
          ? { done: imageProgress.done, total: imageProgress.total }
          : null,
      );
  const previewHeadline = project?.book_profile?.credits_fallback ? t.previewRetry : previewReady && !showPreviewLoading && !showPreviewRetry
    ? project?.purchase_flow?.full_book_ready_at
      ? (project.book_approved_at ? purchaseCopy(lang).approved : purchaseCopy(lang).full)
      : project?.purchase_flow?.stage === "generating_book" ? purchaseCopy(lang).generating
      : project?.book_profile?.stage === "story_approved" && !project?.purchase_flow?.preview_approved_at
        ? t.storyReviewTitle
        : project?.purchase_flow?.preview_approved_at
          ? ORDER_HEADLINE[lang]
          : t.previewReadyTitle
    : t.orderSent;

  const [previewWaitedSec, setPreviewWaitedSec] = useState(0);
  useEffect(() => {
    if (!showPreviewLoading) {
      setPreviewWaitedSec(0);
      return;
    }
    const started = Date.now();
    const id = window.setInterval(() => {
      setPreviewWaitedSec(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(id);
  }, [showPreviewLoading, project?.id]);

  useEffect(() => {
    if (!orderSent) return;
    const title = siteTitle(previewHeadline);
    const apply = () => {
      document.title = title;
    };
    // O meta da rota /app roda no efeito do pai e sobrescreve o título.
    apply();
    const id = window.setTimeout(apply, 0);
    return () => {
      window.clearTimeout(id);
      document.title = siteTitle("Estúdio");
    };
  }, [orderSent, previewHeadline]);

  async function retryPreview() {
    if (!project || isDemo || busy) return;
    setBusy(true);
    setError(null);
    try {
      const brief = getStoryBrief().trim();
      await api.startPreview(project.id, {
        draft_title: !project.book_profile?.stage || project.book_profile.stage === "ficha" ? bookTitle.trim() || undefined : undefined,
        cover_only: !project.purchase_flow?.preview_approved_at,
        brief: brief.slice(0, 2000) || undefined,
        catalog_design_id:
          selectedCatalogId || (project.book_profile?.version === 1
            ? project.book_profile.book_design?.id || "auto"
            : undefined),
      });
      try {
        setJobs(await api.listJobs(project.id));
      } catch {
        /* polling */
      }
    } catch (e) {
      const message = (e as Error).message;
      setError(serviceUnavailable(message) ? t.serviceUnavailable : message);
    } finally {
      setBusy(false);
    }
  }

  async function submitChanges() {
    if (!project || isDemo) return;
    setBusy(true);
    setError(null);
    try {
      const accepted = await api.savePreviewChanges(project.id, {
        title: bookTitle.trim(), theme_description: themeText.trim(),
        story_text: storyDraft.trim(), photo_notes: photoNotes.trim(),
      });
      setJobs((prev) => [...prev, { id: accepted.job_id, project_id: project.id, type: "EBOOK",
        status: "PENDING", provider: null, cost_credits: 0, attempts: 0, error: null,
        created_at: new Date().toISOString(), result: { payload: { preview_chain: true } } }]);
      setReviewDirty(false); setReviewOpen(false); storyTouched.current = false;
      void api.getProject(project.id).then(setProject).catch(() => {});
      setChangesSent(true);
    } catch (e) {
      const message = (e as Error).message;
      setError(serviceUnavailable(message) ? t.serviceUnavailable : message);
    } finally {
      setBusy(false);
    }
  }

  function resetProject() {
    const projectUrl = new URL(window.location.href);
    projectUrl.searchParams.delete("project");
    window.history.replaceState({}, "", `${projectUrl.pathname}${projectUrl.search}${projectUrl.hash}`);
    draftRef.current = null;
    setSelectedCatalogId(null);
    setOnlyName(false);
    setTemaId("");
    setStoryOutfit(""); setChildWay(""); setChildLikes("");
    setAlsoName(""); setAlsoWho(null); setAlsoGender(null);
    setCastWho("child"); setGender("f"); setAskGender(true);
    setArtMode("realista"); setBookLanguages([]); setBookPrimary(null);
    titlePreset.current = null;
    alsoHero.current = null;
    presetApplied.current = true;
    setProject(null);
    setAssets(null);
    setPhotos((cur) => {
      cur.forEach((item) => releasePreview(item.url));
      return [];
    });
    setPhotoTags({}); setPhotoLimitHit(false);
    setOrderSent(false);
    setReviewDirty(false); setReviewOpen(false);
    window.history.replaceState({}, "", "/app");
    setExtras([]);
    setMediaConsent(false);
    setChildName("");
    setChildAge("");
    setBookTitle("");
    setThemeText("");
    setDedication("");
    setDedicationIdeas([]);
    setDedicationOptionsOpen(false);
    setTitleIdeas([]);
    setTitleIdeasError("");
    setStoryDraft("");
    setPhotoNotes("");
    setChangesSent(false);
    storyTouched.current = false;
    titleTouched.current = false;
    setJobs([]);
    setError(null);
    setMissing({});
  }

  function exitDemo() {
    const url = new URL(window.location.href);
    url.searchParams.delete("exemplo");
    const next = `${url.pathname}${url.search}${url.hash}`;
    window.history.replaceState({}, "", next);
    setIsDemo(false);
    resetProject();
    setClientName("");
    setClientDone(false);
    setClientEmail("");
    setClientPhone("");
    setClientAddress("");
    setClientNotes("");
  }

  function toggleColorTheme() {
    setColorTheme((cur) => {
      const next = cur === "light" ? "dark" : "light";
      try {
        localStorage.setItem("theme", next);
      } catch {
        /* ignore */
      }
      return next;
    });
  }

  const fieldsLocked = !!project && (orderSent || project.book_profile?.stage !== "ficha");
  const companions = peopleNames([alsoName], childName);
  /** Quem aparece no livro: protagonista, acompanhante do passo 1 e os personagens adicionados. */
  const cast: CastMember[] = [
    { id: HERO, name: childName, fixed: true, hero: true },
    ...(companions.length ? companions : alsoWho ? [""] : []).map((name, index) => ({ id: `also-${index}`, name, fixed: true })),
    ...extras.map((item) => ({ ...item, fixed: false })),
  ];
  const otherPeople = [...new Set([...companions, ...extras.map((item) => castName(item.name))])].filter(Boolean);
  const groupPhotos = photos.filter((item) => item.who === GROUP_PHOTO);
  /** Quantas fotos mostram esta pessoa (no cartão dela ou marcada numa foto em grupo). */
  function photosOf(member: CastMember) {
    const name = member.hero ? childName.trim() : castName(member.name);
    return photos.filter((item) => item.who === GROUP_PHOTO
      ? Boolean(name) && (photoTags[item.key] ?? []).some((tag) => tag.name === name)
      : item.who === member.id).length;
  }
  /** Cartão com foto e sem nome, ou com o nome de outro personagem. Cartão vazio é ignorado. */
  function extraNameError(): { id: string; text: string } | null {
    const same = (value: string) => castName(value).toLocaleLowerCase();
    const seen = new Set([childName, ...companions].map(same).filter(Boolean));
    for (const item of extras) {
      const name = same(item.name);
      if (!name) {
        if (photos.some((photo) => photo.who === item.id)) return { id: item.id, text: PEOPLE[lang].errName };
        continue;
      }
      if (seen.has(name)) return { id: item.id, text: PEOPLE[lang].errSameName };
      seen.add(name);
    }
    return null;
  }
  function addExtra() {
    extraSeq.current += 1;
    const id = `extra-${extraSeq.current}`;
    setExtras((cur) => (cur.length >= MAX_OTHERS ? cur : [...cur, { id, name: "" }]));
  }
  function renameExtra(id: string, name: string) {
    const before = castName(extras.find((item) => item.id === id)?.name ?? "");
    const after = castName(name);
    setExtras((cur) => cur.map((item) => (item.id === id ? { ...item, name } : item)));
    // Quem já foi marcado numa foto em grupo continua marcado com o nome novo.
    if (before && after && before !== after) {
      setPhotoTags((cur) => Object.fromEntries(Object.entries(cur).map(([key, tags]) =>
        [key, tags.map((tag) => (tag.name === before ? { ...tag, name: after } : tag))])));
    }
  }
  function removeExtra(id: string) {
    const name = castName(extras.find((item) => item.id === id)?.name ?? "");
    photos.filter((item) => item.who === id).forEach((item) => releasePreview(item.url));
    setPhotos((cur) => cur.filter((item) => item.who !== id));
    setPhotoTags((cur) => Object.fromEntries(Object.entries(cur).map(([key, tags]) => [key, tags.filter((tag) => tag.name !== name)])));
    setExtras((cur) => cur.filter((item) => item.id !== id));
    setPhotoLimitHit(false);
  }
  const sitePrimary = lang === "en" ? "en" : lang === "es" ? "es" : "pt-BR";
  const primaryLanguage = bookPrimary ?? sitePrimary;
  const selectedBookLanguages = [primaryLanguage, ...bookLanguages.filter((code) => code !== primaryLanguage)];
  /** Qualquer idioma pode ser o único do livro, mesmo com o site em outro idioma. */
  function toggleBookLanguage(code: string) {
    if (selectedBookLanguages.includes(code)) {
      if (selectedBookLanguages.length === 1) return;
      const rest = selectedBookLanguages.filter((item) => item !== code);
      if (rest[0] !== primaryLanguage) {
        // Título do Catálogo ainda sem mudança acompanha o novo idioma principal.
        const model = catalogModel(selectedCatalogId);
        const short = (value: string) => (value === "pt-BR" ? "pt" : value) as "pt" | "en" | "es";
        if (model && bookTitle === model.titles[short(primaryLanguage)]) setBookTitle(model.titles[short(rest[0])]);
      }
      setBookPrimary(rest[0]);
      setBookLanguages(rest.slice(1));
      return;
    }
    setBookPrimary(primaryLanguage);
    setBookLanguages([...selectedBookLanguages.slice(1), code]);
  }
  const showBook = isDemo || clientDone || accountKind === "account";
  const showClient = !isDemo && !clientDone && accountKind === "guest";

  function finishClient() {
    const next: Partial<Record<FieldKey, true>> = {};
    buyerGaps(next);
    if (applyMissing(next, CLIENT_FIELD_ORDER)) {
      setError(null);
      return;
    }
    setError(null);
    setClientDone(true);
  }

  const addPhotos = useCallback((list: Iterable<File>, who: string = HERO) => {
    const incoming = imageFiles(list);
    if (!incoming.length) return;
    if (incoming.some(unsupportedPhoto)) setError(t.errPhotoFormat);
    const known = new Set(photos.map((item) => item.key));
    const fresh = incoming.filter((file) => !known.has(`${who}|${photoKey(file)}`));
    setPhotoLimitHit(photos.length + fresh.length > PHOTO_LIMIT);
    setPhotos((cur) => {
      const next = [...cur];
      for (const file of fresh) {
        if (next.length >= PHOTO_LIMIT) break;
        const key = `${who}|${photoKey(file)}`;
        if (next.some((item) => item.key === key)) continue;
        next.push({ key, file, url: previewUrl(file), who });
      }
      return next;
    });
    if (who !== HERO && who !== GROUP_PHOTO) return;
    setMissing((cur) => {
      if (!cur.photo) return cur;
      const next = { ...cur };
      delete next.photo;
      return next;
    });
  }, [t, photos]);

  function removePhoto(key: string) {
    setPhotos((cur) => {
      const found = cur.find((item) => item.key === key);
      if (found) releasePreview(found.url);
      return cur.filter((item) => item.key !== key);
    });
    setPhotoLimitHit(false);
  }

  useEffect(() => {
    function onPaste(event: ClipboardEvent) {
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || target?.isContentEditable) return;
      const files = imageFiles(event.clipboardData?.files ?? []);
      if (!files.length) return;
      event.preventDefault();
      addPhotos(files);
    }
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [addPhotos]);
  const primary = subjectCopy(lang, castWho, gender);
  const companionCopy = alsoWho ? subjectCopy(lang, alsoWho, alsoGender) : null;
  const buyer = buyerInfo();
  const buyerNeedsFields =
    !buyer.name || !validEmail(buyer.email) || !buyer.phone || !buyer.address;
  const maxAge = ageLimit(castWho);

  function syncTitle(name: string, companion: string) {
    const preset = titlePreset.current;
    if (!preset || titleTouched.current) return;
    let next = preset.title;
    const typed = name.trim();
    if (preset.hero) next = typed ? next.split(preset.hero).join(typed) : next;
    const hero2 = alsoHero.current;
    const typed2 = companion.trim();
    if (hero2) next = typed2 ? next.split(hero2).join(typed2) : next;
    setBookTitle(next);
    if (next.trim()) clearMissing("title");
  }

  function genderButtons(
    value: StudioGender | null,
    onPick: (next: StudioGender) => void,
    label: string,
    field: "gender" | "alsoGender",
  ) {
    const invalid = Boolean(missing[field]);
    return (
      <div
        className={invalid ? "studio-choice studio-gender is-invalid" : "studio-choice studio-gender"}
        role="group"
        aria-label={label}
        id={`studio-field-${field}`}
        tabIndex={-1}
        aria-invalid={invalid || undefined}
      >
        <span className="studio-choice-label">{label}</span>
        <div className="studio-actions">
          {(["f", "m"] as const).map((choice) => (
            <button
              key={choice}
              type="button"
              className={value === choice ? "studio-pick is-on" : "studio-pick"}
              aria-pressed={value === choice}
              disabled={fieldsLocked}
              onClick={() => {
                onPick(choice);
                clearMissing(field);
              }}
            >
              {choice === "f" ? t.genderF : t.genderM}
            </button>
          ))}
        </div>
        {invalid ? (
          <p className="field-error" role="alert" data-testid={`studio-error-${field}`}>
            {t.errGender}
          </p>
        ) : null}
      </div>
    );
  }

  function fieldAlert(key: FieldKey, text: string) {
    if (!missing[key]) return null;
    return (
      <p className="field-error" id={`studio-field-${key}-error`} role="alert" data-testid={`studio-error-${key}`}>
        {text}
      </p>
    );
  }

  // O Estúdio tem 3 passos (André e Ana, 31/12/2026); com os campos travados, o das fotos não aparece.
  const stepNo = (() => {
    const photos = fieldsLocked ? 0 : 2;
    return { hero: 1, photos, specs: (photos || 1) + 1 };
  })();

  return (
    <div className={`kid studio-app${orderSent ? " is-reviewing-project" : ""}`}>
      <header className="khead" role="banner">
        <div className="khead-inner">
          <a href="/" className="kbrand" aria-label="Story R Us">
            <BrandLogo lang={lang} className="hdr-logo" compactBelow={520} />
          </a>
          <div className="khead-main">
            <div className="khead-top">
              <div className="khead-top-inner">
                <div className="khead-utils">
                  <div
                    className="lang"
                    role="group"
                    aria-label={t.langAria}
                    data-testid="studio-lang"
                  >
                    {langs.map((code) => (
                      <button
                        key={code}
                        type="button"
                        className={lang === code ? "on" : ""}
                        aria-pressed={lang === code}
                        onClick={() => setLang(code)}
                      >
                        {code.toUpperCase()}
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    className="theme-toggle"
                    onClick={toggleColorTheme}
                    aria-label={t.themeToggleAria}
                  >
                    {colorTheme === "dark" ? <IcSun className="ti" /> : <IcMoon className="ti" />}
                    <span className="theme-toggle-label">
                      {colorTheme === "dark" ? t.themeToLight : t.themeToDark}
                    </span>
                  </button>
                  {onLogout && (
                    <a className="kutil" href="/meus-pedidos" data-testid="studio-orders">
                      {t.orders}
                    </a>
                  )}
                  {isOwner && (
                    <a className="kutil" href="/pedidos" data-testid="studio-panel-orders">
                      Pedidos
                    </a>
                  )}
                  {isOwner && (
                    <a className="kutil" href="/usuarios" data-testid="studio-users">
                      Usuários
                    </a>
                  )}
                  {onLogout && (
                    <>
                      <a className="kutil" href="/conta" data-testid="studio-account">
                        {t.account}
                      </a>
                      <button type="button" className="kutil link" onClick={onLogout} data-testid="studio-logout">
                        {t.logout}
                      </button>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </header>

      <div className="ksection site-back-wrap">
        <SiteBackNav />
      </div>

      <main id="studio-main" className="studio-page" aria-busy={busy || undefined}>
        {!orderSent && <StudioIntro lang={lang} />}
        {!orderSent && <PhotoSteps lang={lang} example="studio" />}
        {!orderSent && <StyleTransition lang={lang} books={false} />}
        {project && assets?.photos_authorized === false && (
          <MediaReauthorization projectId={project.id} lang={lang}
            onAuthorized={() => void api.getAssets(project.id).then(setAssets).catch(() => {})} />
        )}
        {orderSent ? (
          <section
            className={`studio-card studio-order studio-review${showPreviewLoading ? " is-preview-building" : ""}`}
            role="status"
            data-testid="studio-order-sent"
            aria-busy={showPreviewLoading || undefined}
          >
            <h2 data-testid={previewHeadline === t.previewReadyTitle ? "studio-preview-ready" : undefined}>
              {previewHeadline}
            </h2>
            {project && <ProjectJourney project={project} lang={lang} />}
            {isDemo && (
              <div className="demo-banner" role="status" aria-live="polite">
                <p>{t.demoBanner}</p>
                <button type="button" className="kbtn kbtn-soft" onClick={exitDemo}>
                  {t.demoCta}
                </button>
              </div>
            )}
            {internalReview && <InternalReviewNotice lang={lang} />}
            {!internalReview && visibleGenerationError && (
              <p className="studio-error" role="alert">
                {visibleGenerationError}
              </p>
            )}
            {!internalReview && openJobErrors.length > 0 && (
              <div data-testid="studio-error-report">
                <h3>{t.errorReport}</h3>
                <ul>
                  {openJobErrors.map((job) => (
                    <li key={job.id}>
                      {job.type}: {userFacingError(job.error, job)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {showPreviewRetry && (
              <>
              {project?.book_profile && <PreviewCopyRecovery key={project.id} project={project} lang={lang} onSaved={(saved) => { setProject(saved); setBookTitle(saved.book_profile?.title || ""); }} />}
              <button
                type="button"
                className="kbtn kbtn-primary studio-create"
                disabled={busy}
                data-testid="studio-retry-preview"
                onClick={() => void retryPreview()}
              >
                {t.previewRetry}
              </button>
              <button type="button" className="link" disabled={busy} onClick={resetProject}>{t.newProject}</button>
              </>
            )}
            {internalReview ? null : showPreviewLoading ? (
              <div className="studio-preview-building" data-testid="studio-preview-building">
                <p className="studio-slogan">{t.previewBuilding}</p>
                <ol className="preview-steps" aria-label={t.ariaProgress}>
                  {previewSteps.map((step) => (
                    <li
                      key={step.id}
                      className={`preview-step is-${step.state}`}
                      data-testid={`studio-preview-step-${step.id}`}
                      data-step-state={step.state}
                    >
                      <span className="preview-step-mark" aria-hidden="true">
                        {step.state === "done" ? "✓" : ""}
                      </span>
                      <span className="preview-step-copy">
                        <span>{masterSteps
                          ? masterStepLabel(t, step.id as MasterPreviewStepId)
                          : previewStepLabel(t, step.id as PreviewStepId)}</span>
                        {(step.state === "now" || step.state === "queued") && <span className="preview-step-hint">
                          {masterSteps
                            ? masterStepHint(t, step.id as MasterPreviewStepId)
                            : previewStepHint(t, step.id as PreviewStepId, step.id === "EBOOK" ? imageActivity : null)}
                        </span>}
                      </span>
                      <span className="preview-step-state">{previewStepStateLabel(t, step.state)}</span>
                    </li>
                  ))}
                </ol>
                <p className="studio-slogan preview-eta">
                  <span data-testid="studio-preview-eta">{t.previewEta(previewEta.min, previewEta.max)}</span>{" "}
                  <span className="preview-elapsed" data-testid="studio-preview-elapsed">{t.previewElapsed(previewWaitedSec)}</span>
                </p>
                <p className="studio-slogan preview-stay">{t.previewStay}</p>
              </div>
            ) : showPreviewRetry ? null : project?.book_profile ? (
              <>
                <MasterBookFlow project={project} jobs={jobs} assets={assets} setProject={setProject} setJobs={setJobs} setAssets={setAssets} canConfirmPayment={isOwner} />
                <button type="button" className="link" onClick={resetProject}>{t.newProject}</button>
              </>
            ) : (
              <>
                <p className="studio-slogan">{t.orderFollowup}</p>

                <div
                  className="result-block studio-review-story"
                  data-testid="studio-story-result"
                  role="region"
                  aria-labelledby="studio-story-result-heading"
                >
                  <h3 className="field-label" id="studio-story-result-heading">
                    {t.storyPagesTitle}
                  </h3>
                  <div className="studio-story-book" lang={lang}>
                    {parseStoryPages(project?.story_text || storyDraft).map((page, index) => (
                      <article
                        key={`story-page-${index}`}
                        className={
                          page.kind === "title"
                            ? "studio-story-page is-title"
                            : "studio-story-page"
                        }
                        data-testid={index === 0 ? "studio-story-text" : undefined}
                      >
                        {page.label ? (
                          <header className="studio-story-page-head">
                            <span className="studio-story-page-num">{page.label}</span>
                          </header>
                        ) : null}
                        <div className="studio-story-verse">
                          {page.lines.map((line, lineIndex) => (
                            <p key={`verse-${index}-${lineIndex}`}>{line}</p>
                          ))}
                        </div>
                      </article>
                    ))}
                  </div>
                </div>

                <PreviewTrio
                  coverUrl={assets?.cover_url ?? assets?.page_images?.[0] ?? null}
                  pageUrl={
                    assets?.page_images?.[assets.cover_url ? 0 : 1] ??
                    assets?.page_images?.[0] ??
                    null
                  }
                  inHandUrl={assets?.in_hand_url ?? null}
                  inHandPresentation={assets?.in_hand_presentation ?? null}
                />

                {project && <PostPreviewFlow project={project} assets={assets} jobs={jobs}
                  isDemo={isDemo} dirty={reviewDirty} showSteps={false} adjusting={reviewOpen || isDemo} onProject={setProject} onJobs={setJobs}
                  onAdjust={() => setReviewOpen(true)} canConfirmPayment={isOwner} />}

                {(reviewOpen || isDemo || !!project?.purchase_flow?.preview_approved_at) && !project?.purchase_flow?.full_book_ready_at && project?.purchase_flow?.stage !== "generating_book" && <details className="purchase-adjustments" open={reviewOpen} onToggle={(e) => setReviewOpen(e.currentTarget.open)}>
                  <summary>{purchaseCopy(lang).adjust}</summary>
                <div
                  className="studio-review-changes"
                  data-testid="studio-review-changes"
                  role="region"
                  aria-labelledby="studio-changes-heading"
                >
                  <h3 className="field-label" id="studio-changes-heading">
                    {t.changesTitle}
                  </h3>
                  <label className="studio-field">
                    {t.bookTitle}
                    <input
                      value={bookTitle}
                      onChange={(e) => {
                        titleTouched.current = true;
                        setBookTitle(e.target.value); setReviewDirty(true); setChangesSent(false);
                      }}
                      onBlur={() => setBookTitle(tidyTitleCase(bookTitle))}
                      placeholder={t.bookTitlePh}
                      maxLength={120}
                      disabled={isDemo || busy}
                      data-testid="studio-review-title"
                    />
                  </label>
                  <label className="studio-field">
                    {t.themeFree}
                    <textarea
                      value={themeText}
                      onChange={(e) => { setThemeText(e.target.value); setReviewDirty(true); setChangesSent(false); }}
                      placeholder={t.themeFreePh}
                      maxLength={500}
                      rows={3}
                      disabled={isDemo || busy}
                      data-testid="studio-review-theme"
                    />
                  </label>
                  <label className="studio-field">
                    {t.storyPagesTitle}
                    <textarea
                      value={storyDraft}
                      onChange={(e) => {
                        storyTouched.current = true;
                        setStoryDraft(e.target.value); setReviewDirty(true); setChangesSent(false);
                      }}
                      placeholder={t.storyPlaceholder}
                      rows={8}
                      disabled={isDemo || busy}
                      data-testid="studio-review-story"
                    />
                  </label>
                  <label className="studio-field">
                    {t.photoChanges}
                    <textarea
                      value={photoNotes}
                      onChange={(e) => { setPhotoNotes(e.target.value); setReviewDirty(true); setChangesSent(false); }}
                      placeholder={t.photoChangesPh}
                      maxLength={500}
                      rows={3}
                      disabled={isDemo || busy}
                      data-testid="studio-review-photo-notes"
                    />
                  </label>
                  {changesSent ? (
                    <p className="muted" role="status" data-testid="studio-changes-received">
                      {t.changesReceived}
                    </p>
                  ) : (
                    <button
                      type="button"
                      className="kbtn kbtn-primary studio-create"
                      disabled={isDemo || busy || !project}
                      data-testid="studio-submit-changes"
                      onClick={() => void submitChanges()}
                    >
                      {t.submitChanges}
                    </button>
                  )}
                </div>

                </details>}

                <button
                  type="button"
                  className="link"
                  onClick={() => (isDemo ? exitDemo() : resetProject())}
                >
                  {isDemo ? t.createMyStory : t.newProject}
                </button>
              </>
            )}
          </section>
        ) : (
          <>
        <section className="studio-card" aria-labelledby="studio-create-heading">
          <h2 id="studio-create-heading">{t.createTitle}</h2>
          <p className="studio-slogan">{t.slogan}</p>

          {(showClient || (showBook && buyerNeedsFields)) && (
            <div className="studio-client" data-testid={showClient ? "studio-client" : "studio-buyer-gap"}>
              <h3 className="field-label">{t.clientTitle}</h3>
              <label className="studio-field">
                {t.clientName}
                <input
                  id="studio-field-clientName"
                  aria-label={t.clientName}
                  disabled={isDemo}
                  value={clientName}
                  onChange={(e) => {
                    setClientName(e.target.value);
                    if (oneLine(e.target.value)) clearMissing("clientName");
                  }}
                  placeholder={t.clientNamePh}
                  maxLength={120}
                  autoComplete="name"
                  aria-invalid={missing.clientName || undefined}
                  aria-describedby={missing.clientName ? "studio-field-clientName-error" : undefined}
                  className={missing.clientName ? "is-invalid" : undefined}
                  data-testid="studio-client-name"
                />
                {fieldAlert("clientName", t.errClientName)}
              </label>
              <label className="studio-field">
                {t.clientEmail}
                <input
                  id="studio-field-clientEmail"
                  aria-label={t.clientEmail}
                  disabled={isDemo}
                  type="email"
                  value={clientEmail}
                  onChange={(e) => {
                    setClientEmail(e.target.value);
                    if (validEmail(oneLine(e.target.value))) clearMissing("clientEmail");
                  }}
                  placeholder={t.clientEmailPh}
                  maxLength={160}
                  autoComplete="email"
                  aria-invalid={missing.clientEmail || undefined}
                  aria-describedby={missing.clientEmail ? "studio-field-clientEmail-error" : undefined}
                  className={missing.clientEmail ? "is-invalid" : undefined}
                  data-testid="studio-client-email"
                />
                {fieldAlert("clientEmail", t.errClientEmail)}
              </label>
              <label className="studio-field">
                {t.clientPhone}
                <input
                  id="studio-field-clientPhone"
                  aria-label={t.clientPhone}
                  disabled={isDemo}
                  type="tel"
                  value={clientPhone}
                  onChange={(e) => {
                    setClientPhone(e.target.value);
                    if (oneLine(e.target.value)) clearMissing("clientPhone");
                  }}
                  placeholder={t.clientPhonePh}
                  maxLength={40}
                  autoComplete="tel"
                  aria-invalid={missing.clientPhone || undefined}
                  aria-describedby={missing.clientPhone ? "studio-field-clientPhone-error" : undefined}
                  className={missing.clientPhone ? "is-invalid" : undefined}
                  data-testid="studio-client-phone"
                />
                {fieldAlert("clientPhone", t.errClientPhone)}
              </label>
              <label className="studio-field">
                {t.clientAddress}
                <textarea
                  id="studio-field-clientAddress"
                  aria-label={t.clientAddress}
                  disabled={isDemo}
                  value={clientAddress}
                  onChange={(e) => {
                    setClientAddress(e.target.value);
                    if (oneLine(e.target.value)) clearMissing("clientAddress");
                  }}
                  placeholder={t.clientAddressPh}
                  maxLength={300}
                  rows={3}
                  autoComplete="street-address"
                  aria-invalid={missing.clientAddress || undefined}
                  aria-describedby={missing.clientAddress ? "studio-field-clientAddress-error" : undefined}
                  className={missing.clientAddress ? "is-invalid" : undefined}
                  data-testid="studio-client-address"
                />
                {fieldAlert("clientAddress", t.errClientAddress)}
              </label>
              <label className="studio-field">
                {t.clientNotes}
                <textarea
                  disabled={isDemo}
                  value={clientNotes}
                  onChange={(e) => setClientNotes(e.target.value)}
                  placeholder={t.clientNotesPh}
                  maxLength={500}
                  rows={2}
                  data-testid="studio-client-notes"
                />
              </label>
              {showClient ? (
                <button type="button" className="kbtn kbtn-go studio-create" onClick={finishClient}>
                  {t.clientContinue}
                </button>
              ) : null}
            </div>
          )}

          {showBook && (
          <>
          {selectedCatalogId && catalogModel(selectedCatalogId) && <section className="studio-chosen" data-testid="studio-selected-catalog-model">
            <p>{lang === "pt" ? "Modelo do Catálogo" : lang === "en" ? "Catalog Model" : "Modelo del Catálogo"}: <strong>{catalogModel(selectedCatalogId)!.titles[lang]}</strong></p>
            <p className="muted">{lang === "pt" ? "O modelo define o visual. Você pode mudar o título inteiro e o tema." : lang === "en" ? "The model defines the visual style. You can change the full title and theme." : "El modelo define el estilo visual. Puedes cambiar el título completo y el tema."}</p>
            <button type="button" className="kbtn kbtn-soft" disabled={busy || previewChainActive} data-testid="studio-leave-catalog" onClick={() => {
              if (project) { resetProject(); return; }
              setSelectedCatalogId(null); setOnlyName(false); setTemaId("");
              titlePreset.current = null; alsoHero.current = null; presetApplied.current = true;
              window.history.replaceState({}, "", "/app");
            }}>{project
              ? (lang === "pt" ? "Desistir Deste Modelo e Começar Outro Livro" : lang === "en" ? "Leave This Model and Start Another Book" : "Dejar Este Modelo y Empezar Otro Libro")
              : (lang === "pt" ? "Sair Deste Modelo e Criar Livremente" : lang === "en" ? "Leave This Model and Create Freely" : "Salir de Este Modelo y Crear Libremente")}</button>
            {project && <p className="muted">{lang === "pt" ? "O projeto atual continua salvo na sua conta. Esta opção abre uma nova criação livre." : lang === "en" ? "Your current project stays saved in your account. This opens a new free creation." : "El proyecto actual sigue guardado en tu cuenta. Esta opción abre una nueva creación libre."}</p>}
            {!catalogModel(selectedCatalogId)!.available ? <p role="alert">{unavailableCatalogCopy(lang)}</p> : <CatalogDesignSamples model={{name: catalogModel(selectedCatalogId)!.titles[lang], sources: catalogModel(selectedCatalogId)!.sources}} lang={lang} />}
          </section>}
          <div className="studio-step" id="studio-step-hero">
          <h3 className="studio-section-title"><span>{stepNo.hero}</span>{FLOW[lang].step[0]}</h3>
          <div className="studio-block">
            <div className="studio-block-fields">
          <div className="studio-grid two">
            <label className="studio-field">
              {primary.name}
              <input
                id="studio-field-name"
                aria-label={primary.name}
                disabled={fieldsLocked}
                value={childName}
                onChange={(e) => {
                  const name = capitalizeChildName(e.target.value);
                  setChildName(name);
                  syncTitle(name, alsoName);
                  if (name.trim()) clearMissing("name");
                }}
                placeholder={primary.namePh}
                maxLength={80}
                aria-invalid={missing.name || undefined}
                aria-describedby={missing.name ? "studio-field-name-error" : undefined}
                className={missing.name ? "is-invalid" : undefined}
              />
              {fieldAlert("name", t.errName)}
            </label>
            <label className="studio-field">
              {primary.age}
              <input
                id="studio-field-age"
                aria-label={primary.age}
                disabled={fieldsLocked}
                type="number"
                inputMode="numeric"
                min={0}
                max={maxAge}
                value={childAge}
                onChange={(e) => {
                  const v = e.target.value;
                  if (v === "") {
                    setChildAge("");
                    return;
                  }
                  const n = Math.max(0, Math.min(maxAge, Math.floor(Number(v))));
                  const next = Number.isNaN(n) ? "" : String(n);
                  setChildAge(next);
                  if (next !== "") clearMissing("age");
                }}
                placeholder={t.childAgePh}
                aria-invalid={missing.age || undefined}
                aria-describedby={missing.age ? "studio-field-age-error" : undefined}
                className={missing.age ? "is-invalid" : undefined}
              />
              {fieldAlert("age", t.errAge)}
            </label>
          </div>
          {askGender ? genderButtons(gender, setGender, t.gender, "gender") : null}
          {companionCopy ? (
            <>
              <label className="studio-field studio-also">
                {companionCopy.name}
                <input
                  id="studio-field-alsoName"
                  aria-label={companionCopy.name}
                  disabled={fieldsLocked}
                  value={alsoName}
                  onChange={(e) => {
                    const name = e.target.value;
                    setAlsoName(name);
                    syncTitle(childName, name);
                    if (name.trim()) clearMissing("alsoName");
                  }}
                  placeholder={companionCopy.namePh}
                  maxLength={80}
                  aria-invalid={missing.alsoName || undefined}
                  aria-describedby={missing.alsoName ? "studio-field-alsoName-error" : undefined}
                  className={missing.alsoName ? "is-invalid" : undefined}
                  data-testid="studio-also-name"
                />
                {fieldAlert("alsoName", t.errAlsoName)}
              </label>
              {askGender ? genderButtons(alsoGender, setAlsoGender, t.gender, "alsoGender") : null}
            </>
          ) : null}

            </div>
          </div>
          <div className="studio-story-part">
          {onlyName ? (
            <p className="studio-chosen" role="status" data-testid="studio-locked-theme">
              <span>{t.themeLocked}</span>
              <b>{themeText || bookTitle}</b>
            </p>
          ) : (
            <>
              <h4 className="studio-part-title">{FLOW[lang].tema}</h4>
              <label className="studio-field">
                {FLOW[lang].themeAsk}
                <textarea
                  id="studio-field-theme"
                  aria-label={FLOW[lang].themeAsk}
                  disabled={fieldsLocked}
                  value={themeText}
                  onChange={(e) => {
                    setThemeText(e.target.value);
                    if (e.target.value.trim()) clearMissing("theme");
                  }}
                  placeholder={t.themeFreePh}
                  maxLength={500}
                  rows={3}
                  aria-invalid={missing.theme || undefined}
                  aria-describedby={missing.theme ? "studio-field-theme-error" : undefined}
                  className={missing.theme ? "is-invalid" : undefined}
                />
                {fieldAlert("theme", t.errTheme)}
              </label>
              <p className="muted field-hint">{t.themeHint}</p>
            </>
          )}

          </div>

          <div className="studio-story-part">
          <h4 className="studio-part-title">{FLOW[lang].cover}</h4>
          <label className="studio-field">
            {FLOW[lang].titleAsk}
            <input
              id="studio-field-title"
              aria-label={FLOW[lang].titleAsk}
              disabled={fieldsLocked}
              value={bookTitle}
              onChange={(e) => {
                titleTouched.current = true;
                setBookTitle(e.target.value);
                if (e.target.value.trim()) clearMissing("title");
              }}
              onBlur={() => setBookTitle(tidyTitleCase(bookTitle))}
              placeholder={t.bookTitlePh}
              maxLength={120}
              aria-invalid={missing.title || undefined}
              aria-describedby={missing.title ? "studio-field-title-error" : undefined}
              className={missing.title ? "is-invalid" : undefined}
            />
            {fieldAlert("title", t.errTitle)}
            <span className="muted">{lang === "pt" ? "Se deixar em branco, sugerimos um título." : lang === "en" ? "Leave blank for a suggested title." : "Déjalo vacío para recibir un título sugerido."}</span>
          </label>
          {!fieldsLocked && !isDemo && (
            <div className="studio-ai-help" data-testid="studio-title-ai">
              <button
                type="button"
                className="kbtn kbtn-soft studio-ai-button"
                disabled={titleIdeasLoading || (!themeText.trim() && !bookTitle.trim())}
                data-testid="studio-suggest-title"
                onClick={() => {
                  setTitleIdeasLoading(true);
                  setTitleIdeasError("");
                  const age = Number(childAge);
                  void api
                    .suggestStudioTitles({
                      theme: themeText.trim(),
                      title: bookTitle.trim(),
                      name: childName.trim(),
                      age: childAge.trim() !== "" && !Number.isNaN(age) ? age : undefined,
                      language: primaryLanguage,
                      companion: alsoName.trim() || undefined,
                      characters: extraNames || undefined,
                    })
                    .then((res) => setTitleIdeas(res.titles.map(tidyTitleCase)))
                    .catch((e: Error) => setTitleIdeasError(serviceUnavailable(e?.message) ? t.serviceUnavailable : AI_HELP[lang].titleAiFail))
                    .finally(() => setTitleIdeasLoading(false));
                }}
              >
                <span aria-hidden="true">✨ </span>{titleIdeasLoading ? AI_HELP[lang].titleAiLoading : titleIdeas.length ? AI_HELP[lang].titleAiAgain : AI_HELP[lang].titleAi}
              </button>
              {!themeText.trim() && !bookTitle.trim() && (
                <p className="muted field-hint">{AI_HELP[lang].titleAiNeedTheme}</p>
              )}
              {titleIdeasError && <p className="muted field-hint" role="status">{titleIdeasError}</p>}
              {titleIdeas.length > 0 && (
                <>
                  <p className="muted field-hint">{AI_HELP[lang].titleAiPick}</p>
                  <ol className="studio-dedication-options" data-testid="studio-title-options">
                    {titleIdeas.map((idea) => (
                      <li key={idea}>
                        <button type="button" className={bookTitle === idea ? "is-selected" : ""} aria-pressed={bookTitle === idea}
                          onClick={() => {
                            titleTouched.current = true;
                            setBookTitle(idea);
                            clearMissing("title");
                          }}>
                          <span>{idea}</span>
                          <span className="studio-dedication-choice">{bookTitle === idea ? AI_HELP[lang].used : AI_HELP[lang].use}</span>
                        </button>
                      </li>
                    ))}
                  </ol>
                </>
              )}
            </div>
          )}

          </div>

          {!onlyName && (
            <div className="studio-story-part">
            <div className="studio-dedication-field">
              <label className="studio-field">
                {t.dedication}
                <textarea
                  disabled={fieldsLocked}
                  value={dedication}
                  onChange={(e) => setDedication(e.target.value)}
                  placeholder={t.dedicationPh}
                  maxLength={500}
                  rows={4}
                  data-testid="studio-dedication"
                />
              </label>
              <p className="master-title-hint">{t.dedicationSignHint}</p>
              <button
                type="button"
                className="kbtn kbtn-soft studio-suggest-dedication"
                disabled={fieldsLocked || improvingDedication}
                data-testid="studio-suggest-dedication"
                onClick={() => {
                  const ready = t.dedicationSuggestions(childName.trim()).map((text) => text.slice(0, 200));
                  const shown = dedicationIdeas.length ? dedicationIdeas : ready;
                  const own = dedication.trim() && !shown.includes(dedication) && !ready.includes(dedication);
                  if (own) {
                    const written = dedication;
                    setImprovingDedication(true);
                    void api
                      .improveDedication(written, childName.trim(), primaryLanguage)
                      .then((res) => setDedication(res.dedication.slice(0, 200)))
                      .catch(() => setDedication(polishDedication(written, childName, lang)))
                      .finally(() => setImprovingDedication(false));
                    return;
                  }
                  if (dedicationOptionsOpen && shown.includes(dedication)) {
                    const next = (shown.indexOf(dedication) + 1) % shown.length;
                    setDedication(shown[next]);
                    return;
                  }
                  const age = Number(childAge);
                  setImprovingDedication(true);
                  void api
                    .suggestDedications({
                      name: childName.trim(),
                      age: childAge.trim() !== "" && !Number.isNaN(age) ? age : undefined,
                      theme: themeText.trim(),
                      title: bookTitle.trim(),
                      draft: "",
                      language: primaryLanguage,
                    })
                    .then((res) => {
                      const ideas = res.dedications.map((text) => text.slice(0, 200));
                      setDedicationIdeas(ideas);
                      setDedicationAiFailed(false);
                      setDedication(ideas[0] ?? "");
                    })
                    .catch(() => {
                      setDedicationIdeas([]);
                      setDedicationAiFailed(true);
                      setDedication(ready[0]);
                    })
                    .finally(() => {
                      setImprovingDedication(false);
                      setDedicationOptionsOpen(true);
                    });
                }}
              >
                {improvingDedication ? "…" : dedication.trim() && !(dedicationIdeas.length ? dedicationIdeas : t.dedicationSuggestions(childName.trim()).map((text) => text.slice(0, 200))).includes(dedication) ? t.improveDedication : <><span aria-hidden="true">✨ </span>{t.suggestDedication}</>}
              </button>
              {dedicationOptionsOpen && dedicationAiFailed && (
                <p className="muted field-hint" role="status">{AI_HELP[lang].dedicationAiFail}</p>
              )}
              {dedicationOptionsOpen && (
                <ol className="studio-dedication-options" data-testid="studio-dedication-options">
                  {(dedicationIdeas.length ? dedicationIdeas : t.dedicationSuggestions(childName.trim()).map((text) => text.slice(0, 200))).map((text) => (
                    <li key={text}>
                      <button type="button" className={dedication === text ? "is-selected" : ""} aria-pressed={dedication === text}
                        disabled={fieldsLocked} onClick={() => setDedication(text)}>
                        <span>{text}</span>
                        <span className="studio-dedication-choice">{dedication === text ? t.dedicationUsed : t.dedicationUse}</span>
                      </button>
                    </li>
                  ))}
                </ol>
              )}
            </div>
            </div>
          )}
          </div>

            {!fieldsLocked && (
              <div className="studio-step" id="studio-step-photos">
              <h3 className="studio-section-title"><span>{stepNo.photos}</span>{FLOW[lang].step[1]}</h3>
              <p className="studio-people-lead">{PEOPLE[lang].lead}</p>
              <CastCards
                lang={lang}
                members={cast}
                photos={photos}
                photoCount={photosOf}
                disabled={isDemo}
                heroPhotoLabel={t.ariaSelectPhoto}
                heroInvalid={Boolean(missing.photo)}
                heroError={fieldAlert("photo", t.errPhotoRequired)}
                nameError={missing.extraName ? extraNameError() : null}
                onName={renameExtra}
                onAdd={addExtra}
                onRemove={removeExtra}
                onPhotos={(id, files) => addPhotos(files, id)}
                onRemovePhoto={removePhoto}
              />
              {photoLimitHit && (
                <p className="field-error" role="alert" data-testid="studio-photo-limit">{PEOPLE[lang].limit(PHOTO_LIMIT)}</p>
              )}
              <div className="studio-block-photo">
              {(otherPeople.length > 0 || groupPhotos.length > 0) && (
                <div className="studio-group-photo" data-testid="studio-group-photo">
                  <p className="studio-group-title">{PEOPLE[lang].group}</p>
                  <p className="muted field-hint">{PEOPLE[lang].groupHint}</p>
                  <label className="kbtn kbtn-soft studio-group-add">
                    {PEOPLE[lang].groupDrop}
                    <input
                      type="file"
                      accept="image/*"
                      multiple
                      disabled={isDemo}
                      data-testid="studio-group-photo-input"
                      onChange={(e) => {
                        addPhotos(e.target.files ?? [], GROUP_PHOTO);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  {groupPhotos.length > 0 && (
                    <ul className="studio-photo-list">
                      {groupPhotos.map((item) => (
                        <li key={item.key} className="is-group">
                          <PhotoTagger
                            url={item.url}
                            names={[childName.trim(), ...otherPeople].filter(Boolean)}
                            tags={photoTags[item.key] ?? []}
                            onChange={(tags) => setPhotoTags((cur) => ({ ...cur, [item.key]: tags }))}
                            lang={lang}
                          />
                          <button type="button" onClick={() => removePhoto(item.key)}>{t.photoRemove}</button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
              <details className="studio-privacy-notice">
                <summary>🔒 {PRIVACY_NOTICE[lang].link}</summary>
                <h4>{PRIVACY_NOTICE[lang].title}</h4>
                <p>{PRIVACY_NOTICE[lang].text}</p>
                <p>{PRIVACY_NOTICE[lang].rights}</p>
                <a href={lang === "en" ? "/privacy" : "/privacidade"} target="_blank" rel="noreferrer">{t.privacyPolicy}</a>
              </details>
              </div>
              </div>
            )}

          <section className="studio-step studio-specs" id="studio-step-specs" aria-labelledby="studio-details-heading">
            <h3 className="studio-section-title" id="studio-details-heading"><span>{stepNo.specs}</span>{FLOW[lang].step[2]}</h3>
            <div className="studio-choices">
            <div className="studio-choice" role="group" aria-label={lang === "pt" ? "Idiomas do Livro" : lang === "en" ? "Book Languages" : "Idiomas del Libro"}>
              <span className="studio-choice-label">{lang === "pt" ? "Idiomas do Livro" : lang === "en" ? "Book Languages" : "Idiomas del Libro"}</span>
              <div className="studio-actions langs">
                {([['pt-BR', 'Português'], ['en', 'English'], ['es', 'Español']] as const).map(([code, label]) => {
                  const selected = selectedBookLanguages.includes(code);
                  return (
                    <button
                      key={code}
                      type="button"
                      className={selected ? "studio-pick is-on" : "studio-pick"}
                      aria-pressed={selected}
                      disabled={fieldsLocked || (selected && selectedBookLanguages.length === 1)}
                      onClick={() => toggleBookLanguage(code)}
                    >
                      {label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="studio-choice" role="group" aria-label={t.artStyle}>
              <span className="studio-choice-label">{t.artStyle}</span>
              <div className="studio-actions">
                {(["realista", "cartoon"] as const).map((choice) => (
                  <button
                    key={choice}
                    type="button"
                    className={artMode === choice ? "studio-pick is-on" : "studio-pick"}
                    aria-pressed={artMode === choice}
                    disabled={fieldsLocked || Boolean(selectedCatalogId)}
                    onClick={() => { if (!selectedCatalogId) setArtMode(choice); }}
                  >
                    {choice === "cartoon" ? t.artCartoon : t.artRealistic}
                  </button>
                ))}
                <a className="studio-pick studio-pick-link" href="/catalogo#educativo" target="_blank" rel="noreferrer" data-testid="studio-educativo">
                  {FLOW[lang].educativo}
                </a>
              </div>
            </div>

            {/* O preço continua no pedido, que já abre com a capa escolhida aqui. */}
            <div className="studio-choice studio-cover" role="group" aria-label={FLOW[lang].cover} data-testid="studio-cover">
              <span className="studio-choice-label">{FLOW[lang].cover}</span>
              <div className="studio-actions">
                {(["hard", "soft"] as const).map((choice) => (
                  <button
                    key={choice}
                    type="button"
                    className={coverType === choice ? "studio-pick is-on" : "studio-pick"}
                    aria-pressed={coverType === choice}
                    disabled={fieldsLocked}
                    onClick={() => setCoverType(choice)}
                  >
                    {choice === "hard" ? t.coverHard : t.coverSoft}
                  </button>
                ))}
              </div>
            </div>
            <div className="studio-choice studio-format" role="group" aria-label={FLOW[lang].size}>
              <span className="studio-choice-label">{FLOW[lang].size}</span>
              <div className="studio-actions" data-testid="studio-format">
                <span className="studio-pick is-on is-fixed">20 × 20 cm</span>
                <span className="studio-pick is-on is-fixed">{FLOW[lang].pages}</span>
              </div>
            </div>
            </div>
            <p className="studio-cover-hint">{FLOW[lang].coverHint}</p>

          {!fieldsLocked && (
            <>
              <div className="studio-story-part studio-step-final" id="studio-step-create">
              <h4 className="studio-part-title">{FLOW[lang].step[3]}</h4>
              <dl className="studio-summary" data-testid="studio-summary">
                <div><dt>{FLOW[lang].sumHero}</dt><dd>{childName.trim() ? `${childName.trim()}${childAge !== "" ? `, ${childAge}` : ""}` : "—"}</dd></div>
                <div><dt>{FLOW[lang].tema}</dt><dd>{themeText.trim() || bookTitle.trim() || "—"}</dd></div>
                <div><dt>{FLOW[lang].titulo}</dt><dd>{bookTitle.trim() || FLOW[lang].sumSuggest}</dd></div>
                {!onlyName && <div><dt>{FLOW[lang].dedicatoria}</dt><dd>{dedication.trim() || "—"}</dd></div>}
                <div><dt>{t.artStyle}</dt><dd>{artMode === "cartoon" ? t.artCartoon : t.artRealistic} · {FLOW[lang].format}</dd></div>
                <div><dt>{FLOW[lang].cover}</dt><dd>{coverType === "hard" ? t.coverHard : t.coverSoft}</dd></div>
                <div><dt>{FLOW[lang].sumPhotos}</dt><dd>{photos.length}</dd></div>
              </dl>
              <label className={missing.consent ? "studio-consent is-invalid" : "studio-consent"}>
                <input
                  id="studio-field-consent"
                  type="checkbox"
                  checked={mediaConsent}
                  disabled={isDemo}
                  data-testid="studio-media-consent"
                  aria-invalid={missing.consent || undefined}
                  aria-describedby={missing.consent ? "studio-field-consent-error" : undefined}
                  onChange={(e) => {
                    setMediaConsent(e.target.checked);
                    if (e.target.checked) clearMissing("consent");
                  }}
                />
                <span>
                  {t.consent}{" "}
                  <a
                    href={lang === "en" ? "/privacy" : "/privacidade"}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {t.privacyPolicy}
                  </a>
                </span>
              </label>
              {fieldAlert("consent", t.errConsentPhoto)}
              {error ? (
                <p className="studio-error" id="studio-form-error" role="alert">
                  {error}
                </p>
              ) : null}
              <button
                type="button"
                className="kbtn kbtn-primary studio-create"
                disabled={isDemo || busy}
                data-testid="studio-generate-book"
                onClick={() => void start()}
              >
                {t.createProject}
              </button>
              </div>
            </>
          )}
          </section>
          </>
          )}
        </section>
          </>
        )}
      </main>
    </div>
  );
}
