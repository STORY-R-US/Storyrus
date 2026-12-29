import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import type { CatalogCardBook, catalogSections } from "./Landing";
import type { Lang } from "./i18n/lang";

const COPY = {
  pt: { more: "Mostrar Mais Livros", next: "Próxima Data", empty: "Nenhum livro disponível nesta seleção.", reset: "Limpar Filtros", catalog: "Ver Todo o Catálogo", create: "Criar Minha História" },
  en: { more: "Show More Books", next: "Coming Up", empty: "No books available in this selection.", reset: "Clear Filters", catalog: "View the Full Catalog", create: "Create My Story" },
  es: { more: "Mostrar Más Libros", next: "Próxima Fecha", empty: "No hay libros disponibles en esta selección.", reset: "Borrar Filtros", catalog: "Ver Todo el Catálogo", create: "Crear Mi Historia" },
};

type Sections = ReturnType<typeof catalogSections>;
type Shelf = { id: string; name: string; color: string; note?: string; books: CatalogCardBook[]; subs: { id: string; name: string; books: CatalogCardBook[] }[] };
/** As datas comemorativas abrem o catálogo, com a mais próxima em destaque. */
const LEAD_SECTION = "ocasioes";
const bookKey = (book: CatalogCardBook) => book.catalogI ?? book.t;
const toTop = () => window.scrollTo({ top: 0, behavior: "instant" });

/** Uma faixa por categoria, igual ao menu do topo: mesmas categorias, temas, nomes e livros.
 *  Um livro aparece em todos os temas a que pertence (André, 17/12/2026), como no menu. */
function catalogShelves(sections: Sections, nextLabel: string): Shelf[] {
  const lead = sections.find((section) => section.id === LEAD_SECTION);
  const nearest = lead?.subs[0];
  const ordered = lead ? [lead, ...sections.filter((section) => section !== lead)] : sections;
  return ordered.flatMap((section) => {
    const placed = new Set<string | number>();
    const subs = section.subs.flatMap((sub) => {
      const own = [...new Map(sub.books.map((book) => [bookKey(book), book])).values()];
      own.forEach((book) => placed.add(bookKey(book)));
      return own.length ? [{ id: sub.id, name: sub.name, books: own }] : [];
    });
    const rest = section.books.filter((book) => !placed.has(bookKey(book)));
    if (rest.length) subs.push({ id: "outros", name: "", books: rest });
    const books = subs.flatMap((sub) => sub.books);
    if (!books.length) return [];
    const note = section === lead && nearest ? `${nextLabel}: ${nearest.name}` : undefined;
    return [{ id: section.id, name: section.name, color: section.color, note, books, subs }];
  });
}

/** One inventory, shared by all locales; pagination never repeats a book. */
export function CatalogBrowser({ books, sections = [], subSections, aliases = [], hash = "", showAll = false, featuredShelf, lang, renderBook }: {
  books: CatalogCardBook[];
  featuredShelf?: { id: string; name: string; indexes: number[]; href: string };
  sections?: Sections;
  /** Temas e subtemas das faixas (os do menu); sem isso, usa os de `sections`. */
  subSections?: Sections;
  /** Página do catálogo: todos os livros de uma vez, sem "Mostrar mais". */
  showAll?: boolean;
  /** Seleções extras aceitas no endereço (ex.: o grupo de duplas do menu). */
  aliases?: { id: string; name: string; color: string; books: CatalogCardBook[] }[];
  hash?: string;
  lang: Lang;
  renderBook: (book: CatalogCardBook) => ReactNode;
}) {
  const [group, setGroup] = useState(hash.replace(/^#/, ""));
  const [more, setLimit] = useState(12);
  const { search } = useLocation();
  /** Tema e subtema são botões, como no menu do topo: ao tocar, ficam só os livros daquele tema. */
  const themeLink = (id: string) => ({ to: `/catalogo${search}#${id}`, onClick: () => { setGroup(id); setLimit(12); toTop(); } });
  const limit = showAll ? Number.POSITIVE_INFINITY : more;
  const lastHash = useRef(hash);
  useEffect(() => {
    setGroup(hash.replace(/^#/, "")); setLimit(12);
    // Tema escolhido no menu com o catálogo já aberto: a lista nova começa do alto.
    if (lastHash.current !== hash) { lastHash.current = hash; toTop(); }
  }, [hash]);
  const t = COPY[lang];
  const options = [
    ...sections.flatMap((section) => [
      { id: section.id, name: section.name, color: section.color, books: section.books },
      ...section.subs.map((sub) => ({ id: `${section.id}-${sub.id}`, name: `${section.name} — ${sub.name}`, color: section.color, books: sub.books })),
    ]),
    ...aliases,
  ];
  const selected = options.find((option) => option.id === group);
  const unique = [...new Map((selected?.books ?? books).map((book) => [bookKey(book), book])).values()];
  const shelves = !selected && sections.length ? catalogShelves(subSections ?? sections, t.next) : [];
  const matches = shelves.length ? shelves.flatMap((shelf) => shelf.books) : unique;
  const shownKeys = new Set(matches.slice(0, limit).map(bookKey));
  const card = (book: CatalogCardBook) => <div className="catalog-result" key={bookKey(book)}>{renderBook(book)}</div>;
  const visibleBooks = matches.slice(0, limit);
  const featuredBooks = featuredShelf?.indexes.flatMap((index) => visibleBooks.filter((book) => book.catalogI === index)) ?? [];
  const featuredKeys = new Set(featuredBooks.map(bookKey));
  return <div className="catalog-browser">
    {selected && <h2 className="catalog-sub-title catalog-bar" id={selected.id} style={{ "--group": selected.color } as CSSProperties}>
      <span className="catalog-bar-name">{selected.name}</span>
    </h2>}
    {shelves.length ? shelves.map((shelf) => {
      const visible = shelf.subs
        .map((sub) => ({ ...sub, books: sub.books.filter((book) => shownKeys.has(bookKey(book))) }))
        .filter((sub) => sub.books.length);
      if (!visible.length) return null;
      return <section className={`catalog-shelf${shelf.note ? " is-lead" : ""}`} key={shelf.id} data-shelf={shelf.id} style={{ "--group": shelf.color } as CSSProperties}>
        <h2 className="catalog-bar">
          <Link className="catalog-bar-name" {...themeLink(shelf.id)}>{shelf.name}</Link>
          {shelf.note && <span className="catalog-bar-note">{shelf.note}</span>}
        </h2>
        <div className="cat-grid catalog-subs">
          {visible.map((sub) => <div className={`catalog-subgroup span-${Math.min(sub.books.length, 3)}`} key={sub.id} data-sub={sub.id}>
            {sub.name ? <h3 className="catalog-subgroup-title"><Link className="theme-btn" {...themeLink(`${shelf.id}-${sub.id}`)}>{sub.name}</Link></h3> : <span className="catalog-subgroup-title" aria-hidden="true">&nbsp;</span>}
            {sub.books.map(card)}
          </div>)}
        </div>
      </section>;
    }) : matches.length ? <div className="cat-grid">{visibleBooks.map((book) => {
      if (!featuredShelf || !featuredKeys.has(bookKey(book))) return card(book);
      if (bookKey(book) !== bookKey(featuredBooks[0])) return null;
      return <section className="catalog-featured" key={featuredShelf.id} data-shelf={featuredShelf.id} aria-labelledby={`shelf-${featuredShelf.id}`}>
        <h3 className="catalog-bar" id={`shelf-${featuredShelf.id}`}><Link className="catalog-bar-name" to={featuredShelf.href}>{featuredShelf.name}</Link></h3>
        <div className="cat-grid">{featuredBooks.map(card)}</div>
      </section>;
    })}</div> : <p className="kcat-empty">{t.empty}</p>}
    <div className="catalog-actions">
      {matches.length > limit && <button type="button" className="kbtn" data-testid="catalog-more" onClick={() => setLimit((value) => value + 12)}>{t.more}</button>}
      {selected && <button type="button" className="kbtn" onClick={() => { setGroup(""); setLimit(12); toTop(); }}>{t.reset}</button>}
      {!matches.length && <><Link to="/catalogo" className="kbtn">{t.catalog}</Link><Link to="/app" className="kbtn kbtn-primary">{t.create}</Link></>}
    </div>
  </div>;
}
