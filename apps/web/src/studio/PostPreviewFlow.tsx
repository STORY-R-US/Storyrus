import { useRef, useState } from "react";
import { api } from "../api";
import type { Job, Project } from "../types";
import type { StudioAssets } from "./assets";
import { useStudioI18n } from "./useStudioI18n";
import { PrintCheckout } from "./PrintCheckout";
import { purchaseCopy } from "./purchaseCopy";
import { StudioStageHeading } from "./StudioStageHeading";

export function PostPreviewFlow({
  project,
  assets,
  jobs,
  isDemo,
  dirty,
  onProject,
  onJobs,
  onAdjust,
  canConfirmPayment = false,
  showSteps = true,
  adjusting = false,
}: {
  project: Project;
  assets: StudioAssets | null;
  jobs: Job[];
  isDemo: boolean;
  dirty: boolean;
  onProject: (project: Project) => void;
  onJobs: (jobs: Job[]) => void;
  onAdjust: () => void;
  canConfirmPayment?: boolean;
  showSteps?: boolean;
  adjusting?: boolean;
}) {
  const { lang } = useStudioI18n();
  const t = purchaseCopy(lang);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const approveRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [notes, setNotes] = useState("");
  const [deliveryOpen, setDeliveryOpen] = useState(false);
  const flow = project.purchase_flow;
  const approved = !!flow?.preview_approved_at && !dirty;
  const fullReady = !!flow?.full_book_ready_at;
  const purchase = flow?.purchase || null;
  const digital = purchase?.fulfillment === "digital";
  // Pedidos pagos antes dos extras não têm escolha salva e mantêm o PDF.
  const ebookIncluded =
    !purchase || purchase.ebook || (digital && !purchase.video);
  const videoJob = [...jobs].reverse().find((j) => j.type === "VIDEO");
  const videoRunning =
    videoJob?.status === "PENDING" || videoJob?.status === "RUNNING";
  const stepLabels = digital
    ? [...t.steps.slice(0, 4), t.digitalStep]
    : t.steps;
  const fullJob = [...jobs]
    .reverse()
    .find((j) => j.result?.payload?.purchase_full_book);
  const language = project.language || "pt-BR";
  const coverUrl =
    assets?.book_cover_url ||
    assets?.previews?.find((shot) => shot.role === "01_CAPA" && shot.language === language)?.url ||
    assets?.previews?.find((shot) => shot.role === "01_CAPA")?.url ||
    assets?.cover_url ||
    null;
  const dedication =
    project.dedication?.trim() ||
    (project.child_name ? t.dedicationFor.replace("{name}", project.child_name) : "");
  const readyPages = (assets?.page_versions || [])
    .filter((item) => item.role === "com_texto" && item.language === language && item.page)
    .sort((a, b) => (a.page || 0) - (b.page || 0))
    .slice(0, 6);
  const dedicationIsRendered = project.book_profile?.dedication_page === 1 &&
    readyPages.some((page) => page.page === 1);
  const active = jobs.some(
    (j) => j.status === "PENDING" || j.status === "RUNNING",
  );
  const step =
    project.book_approved_at && fullReady
      ? 4
      : fullReady || flow?.stage === "generating_book"
        ? 3
        : flow?.stage === "awaiting_payment_confirmation"
          ? 2
          : approved
            ? 1
            : 0;
  async function run(action: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function refresh() {
    onProject(await api.getProject(project.id));
    onJobs(await api.listJobs(project.id));
  }
  const compactReview =
    project.book_profile?.stage === "story_approved" && !flow?.preview_approved_at;
  return (
    <section
      className="purchase-flow"
      id="pedido"
      aria-labelledby="purchase-heading"
      data-testid="purchase-flow"
    >
      {showSteps && !compactReview && (
      <ol className="purchase-steps" aria-label={t.summary}>
        {stepLabels.map((label, i) => (
          <li
            key={label}
            aria-current={i === step ? "step" : undefined}
            className={i <= step ? "is-reached" : ""}
          >
            <span>{i + 1}</span>
            {label}
          </li>
        ))}
      </ol>
      )}
      {!approved ? (
        <>
          <StudioStageHeading id="purchase-heading" title={compactReview ? t.reviewNext : t.next} illustration={2}>
            {!compactReview && <p>{t.intro}</p>}
          </StudioStageHeading>
          {dirty && <p role="status">{t.unsaved}</p>}
          <div className="studio-actions">
            <button
              type="button"
              className="kbtn kbtn-primary"
              disabled={isDemo || busy || active || dirty}
              onClick={() =>
                void run(async () =>
                  onProject(await api.approvePreview(project.id)),
                )
              }
            >
              {t.approve}
            </button>
            {!adjusting && <button type="button" className="kbtn" disabled={isDemo || busy || active} onClick={onAdjust}>
              {t.adjust}
            </button>}
          </div>
        </>
      ) : (
        <>
          <StudioStageHeading id="purchase-heading" illustration={step === 3 ? 1 : 3}
            title={project.book_approved_at && fullReady
              ? digital
                ? t.approvedDigital
                : t.approved
              : fullReady
                ? t.full
                : flow?.stage === "generating_book"
                  ? t.generating
                  : stepLabels[step]} />
          {flow?.stage === "generating_book" && (
            <>
              <p role="status">
                {t.generatingHint}
                {fullJob?.result?.progress?.total
                  ? ` (${fullJob.result.progress.done || 0}/${fullJob.result.progress.total})`
                  : ""}
              </p>
              {(coverUrl || dedication || readyPages.length > 0) && (
                <div className="purchase-sample" data-testid="purchase-sample">
                  {coverUrl && (
                    <figure className="is-cover">
                      <img src={coverUrl} alt={t.readyCover} />
                      <figcaption>{t.readyCover}</figcaption>
                    </figure>
                  )}
                  {dedication && !dedicationIsRendered && (
                    <article className="purchase-dedication">
                      <h4>{t.readyDedication}</h4>
                      <p>{dedication}</p>
                    </article>
                  )}
                  {readyPages.map((page) => (
                    <figure key={`${page.language}-${page.page}`}>
                      <img
                        src={page.thumb_url || page.url}
                        alt={`${t.readyPage} ${page.page}`}
                        loading="lazy"
                        decoding="async"
                      />
                      <figcaption>
                        {t.readyPage} {page.page}
                      </figcaption>
                    </figure>
                  ))}
                </div>
              )}
              {fullJob?.status === "FAILED" && (
                <>
                  <p role="alert">{t.failed}</p>
                  <button
                    type="button"
                    className="kbtn"
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        await api.generatePurchasedBook(project.id);
                        await refresh();
                      })
                    }
                  >
                    {t.retry}
                  </button>
                </>
              )}
            </>
          )}
          {fullReady && (
            <>
              <p>
                {project.book_approved_at
                  ? digital
                    ? t.approvedDigitalHint
                    : t.approvedHint
                  : digital
                    ? t.fullHintDigital
                    : t.fullHint}
              </p>
              {!project.book_approved_at && (
                // O botão de aprovar fica depois das 20 miniaturas: sem este atalho
                // o cliente abre a tela e não vê como continuar.
                <button
                  type="button"
                  className="kbtn kbtn-primary"
                  data-testid="purchase-go-approve"
                  onClick={() =>
                    approveRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })
                  }
                >
                  {t.goApprove}
                </button>
              )}
              <div className="purchase-pages">
                {(project.book_profile
                  ? assets?.page_versions
                      ?.filter(
                        (item) =>
                          item.role === "com_texto" &&
                          item.language === project.language,
                      )
                      .sort((a, b) => (a.page || 0) - (b.page || 0))
                      .map((item) => ({ url: item.url, thumb: item.thumb_url || item.url }))
                  : assets?.page_images?.map((url) => ({ url, thumb: url }))
                )?.map(({ url, thumb }, i) => (
                  // A miniatura carrega rápido; o clique abre a página inteira.
                  <a href={url} key={url} target="_blank" rel="noreferrer">
                    <img
                      src={thumb}
                      alt={`${t.steps[3]} ${i + 1}`}
                      loading="lazy"
                      decoding="async"
                    />
                    <span>{i + 1}</span>
                  </a>
                ))}
              </div>
              {ebookIncluded && assets?.ebook_url && (
                <a
                  className="kbtn"
                  href={assets.ebook_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  {project.book_approved_at ? t.ebookDownload : t.pdf}
                </a>
              )}
              {project.book_approved_at && purchase?.video && (
                <div className="purchase-video" data-testid="purchase-video">
                  <h4>{t.videoItem}</h4>
                  {assets?.video_url ? (
                    <>
                      <video
                        className="purchase-video-player"
                        src={assets.video_url}
                        controls
                        playsInline
                        loop
                      />
                      <a
                        className="kbtn"
                        href={assets.video_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {t.videoOpen}
                      </a>
                    </>
                  ) : videoRunning ? (
                    <p role="status">{t.videoMaking}</p>
                  ) : (
                    <>
                      {videoJob?.status === "FAILED" && (
                        <p role="alert">{t.videoFailed}</p>
                      )}
                      <button
                        type="button"
                        className="kbtn"
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            await api.startStep(project.id, "video");
                            await refresh();
                          })
                        }
                      >
                        {t.videoRetry}
                      </button>
                    </>
                  )}
                </div>
              )}
              {!project.book_approved_at && (
                <div className="purchase-approve" ref={approveRef} data-testid="purchase-approve">
                  <label className="purchase-confirm">
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    {digital ? t.confirmDigital : t.confirm}
                  </label>
                  <button
                    className="kbtn kbtn-primary"
                    type="button"
                    disabled={busy || active || !confirmed}
                    onClick={() =>
                      void run(async () =>
                        onProject(await api.approveBook(project.id)),
                      )
                    }
                  >
                    {digital ? t.finalDigital : t.final}
                  </button>
                  {!confirmed && <p className="master-title-hint">{t.confirmFirst}</p>}
                  {!project.book_profile && (
                    <details>
                      <summary>{t.adjust}</summary>
                      <label className="studio-field">
                        {t.notes}
                        <textarea
                          value={notes}
                          maxLength={500}
                          onChange={(e) => setNotes(e.target.value)}
                        />
                      </label>
                      <button
                        className="kbtn"
                        type="button"
                        disabled={busy || active || notes.trim().length < 3}
                        onClick={() =>
                          void run(async () => {
                            await api.requestBookChanges(project.id, notes);
                            setConfirmed(false);
                            await refresh();
                          })
                        }
                      >
                        {t.sendNotes}
                      </button>
                    </details>
                  )}
                </div>
              )}
            </>
          )}
          {!digital && <button
            type="button"
            className="kbtn"
            onClick={() => {
              setDeliveryOpen(true);
              window.setTimeout(
                () =>
                  document.getElementById("entrega")?.scrollIntoView({
                    behavior: "smooth",
                    block: "start",
                  }),
                0,
              );
            }}
          >
            {t.editDelivery}
          </button>}
          <details
            open={(flow?.stage !== "generating_book" && !fullReady) || deliveryOpen}
            onToggle={(event) => setDeliveryOpen(event.currentTarget.open)}
          >
            <summary>{t.summary}</summary>
            <PrintCheckout
              projectId={project.id}
              onProject={onProject}
              canConfirmPayment={canConfirmPayment}
            />
          </details>
        </>
      )}
      <a className="purchase-orders-link" href="/meus-pedidos">
        {t.myOrders} →
      </a>
      {error && (
        <p className="studio-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
