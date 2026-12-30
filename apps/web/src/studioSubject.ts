import type { Lang } from "./i18n/lang";

/** Quem o livro coloca no centro. O estúdio troca o rótulo e pergunta o gênero. */
export type StudioWho =
  | "child"
  | "pet"
  | "father"
  | "mother"
  | "aunt"
  | "great_grandmother"
  | "cousin"
  | "grandmother"
  | "grandfather";

export type StudioGender = "f" | "m";

export type StudioCast = {
  who: StudioWho;
  gender: StudioGender | null;
  also: { who: StudioWho; gender: StudioGender | null; hero: string | null } | null;
  askGender: boolean;
};

const WHO_CODE: Record<string, StudioWho> = {
  crianca: "child",
  pet: "pet",
  pai: "father",
  mae: "mother",
  tia: "aunt",
  bisavo: "great_grandmother",
  primo: "cousin",
  avo: "grandmother",
  avoh: "grandfather",
};

const CODE_OF: Record<StudioWho, string> = {
  child: "crianca",
  pet: "pet",
  father: "pai",
  mother: "mae",
  aunt: "tia",
  great_grandmother: "bisavo",
  cousin: "primo",
  grandmother: "avo",
  grandfather: "avoh",
};

/** Índice do catálogo → quem entra no formulário. O gênero do exemplo só vem pré-marcado. */
export const CAST_BY_CATALOG: Record<number, { quem: string; genero: StudioGender; quem2?: string; genero2?: StudioGender; heroi2?: string }> = {
  0: { quem: "crianca", genero: "m" },
  1: { quem: "crianca", genero: "f" },
  2: { quem: "crianca", genero: "m" },
  3: { quem: "crianca", genero: "f" },
  4: { quem: "crianca", genero: "m" },
  5: { quem: "crianca", genero: "m" },
  6: { quem: "crianca", genero: "m" },
  7: { quem: "mae", genero: "f" },
  8: { quem: "crianca", genero: "m" },
  9: { quem: "bisavo", genero: "f" },
  10: { quem: "avos", genero: "f" },
  11: { quem: "crianca", genero: "m" },
  12: { quem: "pet", genero: "f" },
  13: { quem: "pet", genero: "m" },
  14: { quem: "crianca", genero: "f" },
  15: { quem: "crianca", genero: "f", quem2: "pai", genero2: "m" },
  16: { quem: "crianca", genero: "f" },
  17: { quem: "crianca", genero: "f" },
  18: { quem: "crianca", genero: "f" },
  19: { quem: "crianca", genero: "m" },
  20: { quem: "tia", genero: "f" },
  21: { quem: "crianca", genero: "m" },
  22: { quem: "pai", genero: "m" },
  23: { quem: "primo", genero: "m" },
  24: { quem: "crianca", genero: "m", quem2: "pet", genero2: "m", heroi2: "Max" },
  25: { quem: "crianca", genero: "f" },
};

type Copy = {
  name: string;
  namePh: string;
  age: string;
  photo: string;
  extras: string;
};

const COPY: Record<Lang, Record<StudioWho, Copy>> = {
  pt: {
    child: {
      name: "Nome do Protagonista",
      namePh: "Ex.: Lila",
      age: "Idade",
      photo: "Foto da Criança",
      extras: "Nomes separados por vírgula. A criança já entra como protagonista.",
    },
    pet: {
      name: "Nome do Pet",
      namePh: "Ex.: Maya",
      age: "Idade do Pet",
      photo: "Foto do Pet",
      extras: "Nomes separados por vírgula. O pet já entra como protagonista.",
    },
    father: {
      name: "Nome do Pai",
      namePh: "Ex.: André",
      age: "Idade do Pai",
      photo: "Foto do Pai",
      extras: "Nomes separados por vírgula. O pai já entra como protagonista.",
    },
    mother: {
      name: "Nome da Mãe",
      namePh: "Ex.: Ana",
      age: "Idade da Mãe",
      photo: "Foto da Mãe",
      extras: "Nomes separados por vírgula. A mãe já entra como protagonista.",
    },
    aunt: {
      name: "Nome da Tia",
      namePh: "Ex.: Helena",
      age: "Idade da Tia",
      photo: "Foto da Tia",
      extras: "Nomes separados por vírgula. A tia já entra como protagonista.",
    },
    great_grandmother: {
      name: "Nome da Bisavó",
      namePh: "Ex.: Rosa",
      age: "Idade da Bisavó",
      photo: "Foto da Bisavó",
      extras: "Nomes separados por vírgula. A bisavó já entra como protagonista.",
    },
    cousin: {
      name: "Nome do Primo",
      namePh: "Ex.: Enzo",
      age: "Idade do Primo",
      photo: "Foto do Primo",
      extras: "Nomes separados por vírgula. O primo já entra como protagonista.",
    },
    grandmother: {
      name: "Nome da Avó",
      namePh: "Ex.: Meme",
      age: "Idade",
      photo: "Foto da Avó e do Avô",
      extras: "Nomes separados por vírgula. A avó e o avô já entram na história.",
    },
    grandfather: {
      name: "Nome do Avô",
      namePh: "Ex.: Tata",
      age: "Idade do Avô",
      photo: "Foto do Avô",
      extras: "Nomes separados por vírgula. O avô já entra como protagonista.",
    },
  },
  en: {
    child: {
      name: "Protagonist's Name",
      namePh: "e.g. Lila",
      age: "Age",
      photo: "Child's Photo",
      extras: "Separate names with commas. The child is already the hero.",
    },
    pet: {
      name: "Pet's Name",
      namePh: "e.g. Maya",
      age: "Pet's Age",
      photo: "Pet's Photo",
      extras: "Separate names with commas. The pet is already the hero.",
    },
    father: {
      name: "Father's Name",
      namePh: "e.g. Andrew",
      age: "Father's Age",
      photo: "Father's Photo",
      extras: "Separate names with commas. The father is already the hero.",
    },
    mother: {
      name: "Mother's Name",
      namePh: "e.g. Ana",
      age: "Mother's Age",
      photo: "Mother's Photo",
      extras: "Separate names with commas. The mother is already the hero.",
    },
    aunt: {
      name: "Aunt's Name",
      namePh: "e.g. Helena",
      age: "Aunt's Age",
      photo: "Aunt's Photo",
      extras: "Separate names with commas. The aunt is already the hero.",
    },
    great_grandmother: {
      name: "Great-grandmother's Name",
      namePh: "e.g. Rosa",
      age: "Great-grandmother's Age",
      photo: "Great-grandmother's Photo",
      extras: "Separate names with commas. The great-grandmother is already the hero.",
    },
    cousin: {
      name: "Cousin's Name",
      namePh: "e.g. Enzo",
      age: "Cousin's Age",
      photo: "Cousin's Photo",
      extras: "Separate names with commas. The cousin is already the hero.",
    },
    grandmother: {
      name: "Grandmother's Name",
      namePh: "e.g. Meme",
      age: "Age",
      photo: "Photo of Grandma and Grandpa",
      extras: "Separate names with commas. Grandma and grandpa are already in the story.",
    },
    grandfather: {
      name: "Grandfather's Name",
      namePh: "e.g. Tata",
      age: "Grandfather's Age",
      photo: "Grandfather's Photo",
      extras: "Separate names with commas. The grandfather is already the hero.",
    },
  },
  es: {
    child: {
      name: "Nombre del Protagonista",
      namePh: "Ej.: Lila",
      age: "Edad",
      photo: "Foto del Niño/a",
      extras: "Separa los nombres con comas. El niño ya entra como protagonista.",
    },
    pet: {
      name: "Nombre de la Mascota",
      namePh: "Ej.: Maya",
      age: "Edad de la Mascota",
      photo: "Foto de la Mascota",
      extras: "Separa los nombres con comas. La mascota ya entra como protagonista.",
    },
    father: {
      name: "Nombre del Papá",
      namePh: "Ej.: Andrés",
      age: "Edad del Papá",
      photo: "Foto del Papá",
      extras: "Separa los nombres con comas. El papá ya entra como protagonista.",
    },
    mother: {
      name: "Nombre de la Mamá",
      namePh: "Ej.: Ana",
      age: "Edad de la Mamá",
      photo: "Foto de la Mamá",
      extras: "Separa los nombres con comas. La mamá ya entra como protagonista.",
    },
    aunt: {
      name: "Nombre de la Tía",
      namePh: "Ej.: Helena",
      age: "Edad de la Tía",
      photo: "Foto de la Tía",
      extras: "Separa los nombres con comas. La tía ya entra como protagonista.",
    },
    great_grandmother: {
      name: "Nombre de la Bisabuela",
      namePh: "Ej.: Rosa",
      age: "Edad de la Bisabuela",
      photo: "Foto de la Bisabuela",
      extras: "Separa los nombres con comas. La bisabuela ya entra como protagonista.",
    },
    cousin: {
      name: "Nombre del Primo",
      namePh: "Ej.: Enzo",
      age: "Edad del Primo",
      photo: "Foto del Primo",
      extras: "Separa los nombres con comas. El primo ya entra como protagonista.",
    },
    grandmother: {
      name: "Nombre de la Abuela",
      namePh: "Ej.: Meme",
      age: "Edad",
      photo: "Foto de la Abuela y el Abuelo",
      extras: "Separa los nombres con comas. La abuela y el abuelo ya entran en la historia.",
    },
    grandfather: {
      name: "Nombre del Abuelo",
      namePh: "Ej.: Tata",
      age: "Edad del Abuelo",
      photo: "Foto del Abuelo",
      extras: "Separa los nombres con comas. El abuelo ya entra como protagonista.",
    },
  },
};

const COUSIN_F: Record<Lang, Pick<Copy, "name" | "namePh" | "age" | "photo" | "extras">> = {
  pt: {
    name: "Nome da Prima",
    namePh: "Ex.: Enza",
    age: "Idade da Prima",
    photo: "Foto da Prima",
    extras: "Nomes separados por vírgula. A prima já entra como protagonista.",
  },
  en: {
    name: "Cousin's Name",
    namePh: "e.g. Enza",
    age: "Cousin's Age",
    photo: "Cousin's Photo",
    extras: "Separate names with commas. The cousin is already the hero.",
  },
  es: {
    name: "Nombre de la Prima",
    namePh: "Ej.: Enza",
    age: "Edad de la Prima",
    photo: "Foto de la Prima",
    extras: "Separa los nombres con comas. La prima ya entra como protagonista.",
  },
};

function asGender(raw: string | null): StudioGender | null {
  return raw === "f" || raw === "m" ? raw : null;
}

function asWho(raw: string | null): StudioWho | null {
  if (!raw) return null;
  return WHO_CODE[raw] ?? null;
}

export function emptyCast(): StudioCast {
  return { who: "child", gender: null, also: null, askGender: true };
}

export function castFromQuery(q: URLSearchParams): StudioCast {
  const quem = q.get("quem");
  if (quem === "avos") {
    return {
      who: "grandmother",
      gender: "f",
      also: { who: "grandfather", gender: "m", hero: q.get("heroi2") },
      askGender: false,
    };
  }
  const who = asWho(quem) ?? "child";
  const alsoWho = asWho(q.get("quem2"));
  return {
    who,
    gender: asGender(q.get("genero")),
    also: alsoWho
      ? { who: alsoWho, gender: asGender(q.get("genero2")), hero: q.get("heroi2") }
      : null,
    askGender: true,
  };
}

export function subjectCode(who: StudioWho): string {
  return CODE_OF[who];
}

export function ageLimit(_who: StudioWho): number {
  return 120;
}

export function subjectCopy(lang: Lang, who: StudioWho, gender: StudioGender | null): Copy {
  if (who === "cousin" && gender === "f") return COUSIN_F[lang];
  return COPY[lang][who];
}
