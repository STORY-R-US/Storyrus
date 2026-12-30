import type { ReactNode } from "react";

import { MAX_OTHERS, type CastMember, type CastPhoto } from "./photoPeople";

/**
 * Passo 2 do Estúdio (30/12/2026, pedido da Ana): um cartão por personagem, com
 * nome e fotos, no formato do Passo a Passo. As fotos já entram com o dono certo,
 * sem precisar dizer depois quem é quem.
 */
const COPY = {
  pt: {
    character: (n: number) => `Personagem ${n}`,
    hero: "Protagonista",
    nameLabel: "Nome do Personagem",
    namePh: "Ex.: Vovó Ana",
    fromStep1: "Preencha o nome no passo 1",
    drop: "Envie as Fotos",
    dropHint: "De 3 a 5 fotos nítidas",
    more: "+ Mais Fotos",
    select: (name: string) => `Selecionar fotos de ${name}`,
    count: (n: number) => (n === 1 ? "1 foto" : `${n} fotos`),
    noPhoto: "Sem foto: o rosto será inventado",
    remove: "Tirar Personagem",
    removePhoto: (file: string) => `Remover foto ${file}`,
    add: "Adicionar Personagem",
    addHint: "Família, amigos ou animais que aparecem na história.",
  },
  en: {
    character: (n: number) => `Character ${n}`,
    hero: "Main Character",
    nameLabel: "Character's Name",
    namePh: "e.g. Grandma Ann",
    fromStep1: "Fill in the name in step 1",
    drop: "Send the Photos",
    dropHint: "3 to 5 clear photos",
    more: "+ More Photos",
    select: (name: string) => `Select photos of ${name}`,
    count: (n: number) => (n === 1 ? "1 photo" : `${n} photos`),
    noPhoto: "No photo: the face will be invented",
    remove: "Remove Character",
    removePhoto: (file: string) => `Remove photo ${file}`,
    add: "Add Character",
    addHint: "Family, friends or pets who appear in the story.",
  },
  es: {
    character: (n: number) => `Personaje ${n}`,
    hero: "Protagonista",
    nameLabel: "Nombre del Personaje",
    namePh: "Ej.: Abuela Ana",
    fromStep1: "Completa el nombre en el paso 1",
    drop: "Envía las Fotos",
    dropHint: "De 3 a 5 fotos nítidas",
    more: "+ Más Fotos",
    select: (name: string) => `Seleccionar fotos de ${name}`,
    count: (n: number) => (n === 1 ? "1 foto" : `${n} fotos`),
    noPhoto: "Sin foto: la cara será inventada",
    remove: "Quitar Personaje",
    removePhoto: (file: string) => `Quitar foto ${file}`,
    add: "Agregar Personaje",
    addHint: "Familia, amigos o mascotas que aparecen en la historia.",
  },
} as const;

export function CastCards({
  lang, members, photos, photoCount, disabled, heroPhotoLabel, heroInvalid, heroError, nameError,
  onName, onAdd, onRemove, onPhotos, onRemovePhoto,
}: {
  lang: "pt" | "en" | "es";
  members: CastMember[];
  photos: CastPhoto[];
  /** Fotos em que a pessoa aparece, contando as fotos em grupo. */
  photoCount: (member: CastMember) => number;
  disabled: boolean;
  heroPhotoLabel: string;
  heroInvalid: boolean;
  heroError: ReactNode;
  nameError: { id: string; text: string } | null;
  onName: (id: string, name: string) => void;
  onAdd: () => void;
  onRemove: (id: string) => void;
  onPhotos: (id: string, files: Iterable<File>) => void;
  onRemovePhoto: (key: string) => void;
}) {
  const t = COPY[lang];
  return (
    <ul className="studio-cast" data-testid="studio-cast">
      {members.map((member, index) => {
        const own = photos.filter((item) => item.who === member.id);
        const count = photoCount(member);
        const label = member.name.trim() || t.character(index + 1);
        const badName = nameError?.id === member.id;
        const invalid = Boolean(member.hero && heroInvalid);
        return (
          <li key={member.id} className="studio-cast-card" data-testid="studio-cast-card">
            <span className="studio-cast-num" aria-hidden="true">{index + 1}</span>
            <div
              id={member.hero ? "studio-field-photo" : undefined}
              tabIndex={member.hero ? -1 : undefined}
              className={`studio-cast-media${own.length ? " has-photo" : ""}${invalid ? " is-invalid" : ""}`}
              aria-invalid={invalid || undefined}
              data-testid={member.hero ? "studio-photo-drop" : "studio-cast-drop"}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                if (!disabled) onPhotos(member.id, e.dataTransfer.files);
              }}
            >
              {own.length > 0 && <img src={own[0].url} alt="" />}
              <input
                type="file"
                accept="image/*"
                multiple
                disabled={disabled}
                aria-label={member.hero ? heroPhotoLabel : t.select(label)}
                data-testid={member.hero ? "studio-photo-input" : "studio-cast-photo-input"}
                onChange={(e) => {
                  onPhotos(member.id, e.target.files ?? []);
                  e.target.value = "";
                }}
              />
              {own.length > 0 ? (
                <span className="studio-cast-more">{t.more}</span>
              ) : (
                <span className="studio-cast-empty">
                  <b>{t.drop}</b>
                  <span>{t.dropHint}</span>
                </span>
              )}
            </div>
            <div className="studio-cast-body">
              <span className="studio-cast-role">{member.hero ? t.hero : t.character(index + 1)}</span>
              {member.fixed ? (
                <strong className={member.name.trim() ? "studio-cast-name" : "studio-cast-name is-empty"}>
                  {member.name.trim() || t.fromStep1}
                </strong>
              ) : (
                <input
                  id={badName ? "studio-field-extraName" : undefined}
                  className={badName ? "is-invalid" : undefined}
                  value={member.name}
                  disabled={disabled}
                  maxLength={60}
                  placeholder={t.namePh}
                  aria-label={`${t.nameLabel} ${index + 1}`}
                  aria-invalid={badName || undefined}
                  aria-describedby={badName ? "studio-field-extraName-error" : undefined}
                  data-testid="studio-cast-name"
                  onChange={(e) => onName(member.id, e.target.value)}
                />
              )}
              {badName && (
                <span id="studio-field-extraName-error" className="field-error" role="alert" data-testid="studio-error-extraName">
                  {nameError.text}
                </span>
              )}
              <span className="studio-cast-count">{count ? t.count(count) : member.hero ? "" : t.noPhoto}</span>
              {member.hero ? heroError : null}
              {own.length > 0 && (
                <ul className="studio-cast-thumbs">
                  {own.map((item) => (
                    <li key={item.key}>
                      <img src={item.url} alt={item.file.name} />
                      <button type="button" aria-label={t.removePhoto(item.file.name)} onClick={() => onRemovePhoto(item.key)}>×</button>
                    </li>
                  ))}
                </ul>
              )}
              {!member.fixed && (
                <button type="button" className="studio-cast-remove" aria-label={`${t.remove}: ${label}`} disabled={disabled} onClick={() => onRemove(member.id)}>
                  {t.remove}
                </button>
              )}
            </div>
          </li>
        );
      })}
      {members.length <= MAX_OTHERS && (
        <li className="studio-cast-add">
          <button type="button" disabled={disabled} data-testid="studio-cast-add" onClick={onAdd}>
            <span className="studio-cast-plus" aria-hidden="true">+</span>
            <b>{t.add}</b>
            <span>{t.addHint}</span>
          </button>
        </li>
      )}
    </ul>
  );
}
