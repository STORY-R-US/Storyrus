import type { Lang } from "./i18n/lang";
import { CL_REGIONS } from "./clRegions";

export type CountryOption = {
  code: string;
  label: Record<Lang, string>;
};

export type CountryGroup = {
  id: "americas" | "europe" | "other";
  label: Record<Lang, string>;
  countries: CountryOption[];
};

export type RegionOption = { value: string; label: string };

export type AddressLayout = "latam" | "us";

export type RegionProfile = {
  layout: AddressLayout;
  postalLabel: Record<Lang, string>;
  postalPlaceholder: string;
  /** Formatos do código postal, do mais curto ao mais longo: 0 = número, A = letra. Sem formato, fica como a pessoa digitou. */
  postalFormats?: string[];
  /** Países em que quase ninguém usa (ou não existe) código postal: o campo fica opcional. */
  postalRequired: boolean;
  streetPlaceholder: Record<Lang, string>;
  numberLabel: Record<Lang, string>;
  numberPlaceholder: Record<Lang, string>;
  numberRequired: boolean;
  complementLabel: Record<Lang, string>;
  showComplement: boolean;
  districtLabel: Record<Lang, string>;
  showDistrict: boolean;
  districtRequired: boolean;
  stateLabel: Record<Lang, string>;
  stateOptions?: RegionOption[];
  phonePlaceholder: string;
};

const L = (pt: string, en: string, es: string): Record<Lang, string> => ({ pt, en, es });

const US_STATES: RegionOption[] = [
  { value: "AL", label: "Alabama" },
  { value: "AK", label: "Alaska" },
  { value: "AZ", label: "Arizona" },
  { value: "AR", label: "Arkansas" },
  { value: "CA", label: "California" },
  { value: "CO", label: "Colorado" },
  { value: "CT", label: "Connecticut" },
  { value: "DE", label: "Delaware" },
  { value: "DC", label: "District of Columbia" },
  { value: "FL", label: "Florida" },
  { value: "GA", label: "Georgia" },
  { value: "HI", label: "Hawaii" },
  { value: "ID", label: "Idaho" },
  { value: "IL", label: "Illinois" },
  { value: "IN", label: "Indiana" },
  { value: "IA", label: "Iowa" },
  { value: "KS", label: "Kansas" },
  { value: "KY", label: "Kentucky" },
  { value: "LA", label: "Louisiana" },
  { value: "ME", label: "Maine" },
  { value: "MD", label: "Maryland" },
  { value: "MA", label: "Massachusetts" },
  { value: "MI", label: "Michigan" },
  { value: "MN", label: "Minnesota" },
  { value: "MS", label: "Mississippi" },
  { value: "MO", label: "Missouri" },
  { value: "MT", label: "Montana" },
  { value: "NE", label: "Nebraska" },
  { value: "NV", label: "Nevada" },
  { value: "NH", label: "New Hampshire" },
  { value: "NJ", label: "New Jersey" },
  { value: "NM", label: "New Mexico" },
  { value: "NY", label: "New York" },
  { value: "NC", label: "North Carolina" },
  { value: "ND", label: "North Dakota" },
  { value: "OH", label: "Ohio" },
  { value: "OK", label: "Oklahoma" },
  { value: "OR", label: "Oregon" },
  { value: "PA", label: "Pennsylvania" },
  { value: "RI", label: "Rhode Island" },
  { value: "SC", label: "South Carolina" },
  { value: "SD", label: "South Dakota" },
  { value: "TN", label: "Tennessee" },
  { value: "TX", label: "Texas" },
  { value: "UT", label: "Utah" },
  { value: "VT", label: "Vermont" },
  { value: "VA", label: "Virginia" },
  { value: "WA", label: "Washington" },
  { value: "WV", label: "West Virginia" },
  { value: "WI", label: "Wisconsin" },
  { value: "WY", label: "Wyoming" },
];

const BR_UFS: RegionOption[] = [
  { value: "AC", label: "AC" },
  { value: "AL", label: "AL" },
  { value: "AP", label: "AP" },
  { value: "AM", label: "AM" },
  { value: "BA", label: "BA" },
  { value: "CE", label: "CE" },
  { value: "DF", label: "DF" },
  { value: "ES", label: "ES" },
  { value: "GO", label: "GO" },
  { value: "MA", label: "MA" },
  { value: "MT", label: "MT" },
  { value: "MS", label: "MS" },
  { value: "MG", label: "MG" },
  { value: "PA", label: "PA" },
  { value: "PB", label: "PB" },
  { value: "PR", label: "PR" },
  { value: "PE", label: "PE" },
  { value: "PI", label: "PI" },
  { value: "RJ", label: "RJ" },
  { value: "RN", label: "RN" },
  { value: "RS", label: "RS" },
  { value: "RO", label: "RO" },
  { value: "RR", label: "RR" },
  { value: "SC", label: "SC" },
  { value: "SP", label: "SP" },
  { value: "SE", label: "SE" },
  { value: "TO", label: "TO" },
];

const MX_STATES: RegionOption[] = [
  { value: "AGU", label: "Aguascalientes" },
  { value: "BCN", label: "Baja California" },
  { value: "BCS", label: "Baja California Sur" },
  { value: "CAM", label: "Campeche" },
  { value: "CHP", label: "Chiapas" },
  { value: "CHH", label: "Chihuahua" },
  { value: "CMX", label: "Ciudad de México" },
  { value: "COA", label: "Coahuila" },
  { value: "COL", label: "Colima" },
  { value: "DUR", label: "Durango" },
  { value: "GTO", label: "Guanajuato" },
  { value: "GRO", label: "Guerrero" },
  { value: "HID", label: "Hidalgo" },
  { value: "JAL", label: "Jalisco" },
  { value: "MEX", label: "Estado de México" },
  { value: "MIC", label: "Michoacán" },
  { value: "MOR", label: "Morelos" },
  { value: "NAY", label: "Nayarit" },
  { value: "NLE", label: "Nuevo León" },
  { value: "OAX", label: "Oaxaca" },
  { value: "PUE", label: "Puebla" },
  { value: "QUE", label: "Querétaro" },
  { value: "ROO", label: "Quintana Roo" },
  { value: "SLP", label: "San Luis Potosí" },
  { value: "SIN", label: "Sinaloa" },
  { value: "SON", label: "Sonora" },
  { value: "TAB", label: "Tabasco" },
  { value: "TAM", label: "Tamaulipas" },
  { value: "TLA", label: "Tlaxcala" },
  { value: "VER", label: "Veracruz" },
  { value: "YUC", label: "Yucatán" },
  { value: "ZAC", label: "Zacatecas" },
];

const AR_PROVINCES: RegionOption[] = [
  { value: "CABA", label: "CABA" },
  { value: "Buenos Aires", label: "Buenos Aires" },
  { value: "Catamarca", label: "Catamarca" },
  { value: "Chaco", label: "Chaco" },
  { value: "Chubut", label: "Chubut" },
  { value: "Córdoba", label: "Córdoba" },
  { value: "Corrientes", label: "Corrientes" },
  { value: "Entre Ríos", label: "Entre Ríos" },
  { value: "Formosa", label: "Formosa" },
  { value: "Jujuy", label: "Jujuy" },
  { value: "La Pampa", label: "La Pampa" },
  { value: "La Rioja", label: "La Rioja" },
  { value: "Mendoza", label: "Mendoza" },
  { value: "Misiones", label: "Misiones" },
  { value: "Neuquén", label: "Neuquén" },
  { value: "Río Negro", label: "Río Negro" },
  { value: "Salta", label: "Salta" },
  { value: "San Juan", label: "San Juan" },
  { value: "San Luis", label: "San Luis" },
  { value: "Santa Cruz", label: "Santa Cruz" },
  { value: "Santa Fe", label: "Santa Fe" },
  { value: "Santiago del Estero", label: "Santiago del Estero" },
  { value: "Tierra del Fuego", label: "Tierra del Fuego" },
  { value: "Tucumán", label: "Tucumán" },
];

function latam(overrides: Partial<RegionProfile> = {}): RegionProfile {
  return {
    layout: "latam",
    postalLabel: L("Código Postal", "Postal Code", "Código Postal"),
    postalPlaceholder: "00000",
    postalRequired: true,
    streetPlaceholder: L("Rua, avenida…", "Street name", "Calle, avenida…"),
    numberLabel: L("Número", "Number", "Número"),
    numberPlaceholder: L("123", "123", "123"),
    numberRequired: true,
    complementLabel: L("Complemento (Opcional)", "Apt / Unit (Optional)", "Complemento (Opcional)"),
    showComplement: true,
    districtLabel: L("Bairro (Opcional)", "Neighborhood (Optional)", "Barrio (Opcional)"),
    showDistrict: true,
    districtRequired: false,
    stateLabel: L("Estado / Região", "State / Region", "Estado / Región"),
    phonePlaceholder: "+00 000 000 0000",
    ...overrides,
  };
}

const PROFILES: Record<string, RegionProfile> = {
  BR: latam({
    postalLabel: L("CEP", "ZIP (CEP)", "CEP"),
    postalPlaceholder: "01310-100",
    postalFormats: ["00000-000"],
    streetPlaceholder: L("Av. Paulista", "Av. Paulista", "Av. Paulista"),
    districtLabel: L("Bairro", "Neighborhood", "Barrio"),
    districtRequired: true,
    stateLabel: L("UF", "State (UF)", "UF"),
    stateOptions: BR_UFS,
    phonePlaceholder: "(11) 99999-9999",
  }),
  US: {
    layout: "us",
    postalLabel: L("ZIP", "ZIP Code", "ZIP"),
    postalPlaceholder: "90210",
    postalFormats: ["00000"],
    postalRequired: true,
    streetPlaceholder: L("100 Rodeo Drive", "100 Rodeo Drive", "100 Rodeo Drive"),
    numberLabel: L("Apto / Unidade (Opcional)", "Apt / Suite (Optional)", "Apto / Unidad (Opcional)"),
    numberPlaceholder: L("Apto 4B", "Apt 4B", "Apto 4B"),
    numberRequired: false,
    complementLabel: L("Complemento", "Apt / Suite", "Complemento"),
    showComplement: false,
    districtLabel: L("Bairro", "Neighborhood", "Barrio"),
    showDistrict: false,
    districtRequired: false,
    stateLabel: L("Estado", "State", "Estado"),
    stateOptions: US_STATES,
    phonePlaceholder: "(555) 123-4567",
  },
  MX: latam({
    postalLabel: L("Código Postal", "Postal Code", "Código Postal"),
    postalPlaceholder: "06600",
    postalFormats: ["00000"],
    streetPlaceholder: L("Av. Reforma", "Av. Reforma", "Av. Reforma"),
    districtLabel: L("Colonia (Opcional)", "Colonia (Optional)", "Colonia (Opcional)"),
    stateLabel: L("Estado", "State", "Estado"),
    stateOptions: MX_STATES,
    phonePlaceholder: "55 1234 5678",
  }),
  AR: latam({
    postalLabel: L("CPA / Código Postal", "Postal Code", "CPA / Código Postal"),
    postalPlaceholder: "1000",
    postalFormats: ["0000", "A0000AAA"],
    streetPlaceholder: L("Av. Corrientes", "Av. Corrientes", "Av. Corrientes"),
    districtLabel: L("Barrio (Opcional)", "Barrio (Optional)", "Barrio (Opcional)"),
    stateLabel: L("Província", "Province", "Provincia"),
    stateOptions: AR_PROVINCES,
    phonePlaceholder: "11 1234-5678",
  }),
  CL: latam({
    postalLabel: L("Código Postal (Opcional)", "Postal Code (Optional)", "Código Postal (Opcional)"),
    postalPlaceholder: "8320000",
    postalFormats: ["0000000"],
    postalRequired: false,
    districtLabel: L("Comuna", "Comuna", "Comuna"),
    districtRequired: true,
    stateLabel: L("Região", "Region", "Región"),
    stateOptions: CL_REGIONS.map(([value, label]) => ({ value, label })),
    phonePlaceholder: "9 1234 5678",
  }),
  CO: latam({
    postalPlaceholder: "110111",
    postalFormats: ["000000"],
    districtLabel: L("Barrio (Opcional)", "Barrio (Optional)", "Barrio (Opcional)"),
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "300 123 4567",
  }),
  PE: latam({
    postalPlaceholder: "15001",
    postalFormats: ["00000"],
    districtLabel: L("Distrito (Opcional)", "District (Optional)", "Distrito (Opcional)"),
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "999 123 456",
  }),
  UY: latam({
    postalPlaceholder: "11000",
    postalFormats: ["00000"],
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "94 123 456",
  }),
  PY: latam({
    postalPlaceholder: "1209",
    postalFormats: ["0000", "000000"],
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "981 123 456",
  }),
  BO: latam({
    postalLabel: L("Código Postal (Opcional)", "Postal Code (Optional)", "Código Postal (Opcional)"),
    postalPlaceholder: "0000",
    postalRequired: false,
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "7 123 4567",
  }),
  EC: latam({
    postalPlaceholder: "170150",
    postalFormats: ["000000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "99 123 4567",
  }),
  VE: latam({
    postalPlaceholder: "1010",
    postalFormats: ["0000"],
    stateLabel: L("Estado", "State", "Estado"),
    phonePlaceholder: "412 123 4567",
  }),
  CR: latam({
    postalPlaceholder: "10101",
    postalFormats: ["00000"],
    districtLabel: L("Distrito (Opcional)", "District (Optional)", "Distrito (Opcional)"),
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "8888 1234",
  }),
  PA: latam({
    postalLabel: L("Código Postal (Opcional)", "Postal Code (Optional)", "Código Postal (Opcional)"),
    postalPlaceholder: "0801",
    postalFormats: ["0000"],
    postalRequired: false,
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "6000 1234",
  }),
  DO: latam({
    postalPlaceholder: "10101",
    postalFormats: ["00000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "809 123 4567",
  }),
  GT: latam({
    postalPlaceholder: "01001",
    postalFormats: ["00000"],
    stateLabel: L("Departamento", "Department", "Departamento"),
    phonePlaceholder: "5123 4567",
  }),
  CA: {
    layout: "us",
    postalLabel: L("Código Postal", "Postal Code", "Código Postal"),
    postalPlaceholder: "M5V 3L9",
    postalFormats: ["A0A 0A0"],
    postalRequired: true,
    streetPlaceholder: L("100 Queen St W", "100 Queen St W", "100 Queen St W"),
    numberLabel: L("Apto / Unidade (Opcional)", "Apt / Suite (Optional)", "Apto / Unidad (Opcional)"),
    numberPlaceholder: L("Apto 4B", "Apt 4B", "Apto 4B"),
    numberRequired: false,
    complementLabel: L("Complemento", "Apt / Suite", "Complemento"),
    showComplement: false,
    districtLabel: L("Bairro", "Neighborhood", "Barrio"),
    showDistrict: false,
    districtRequired: false,
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "(416) 555-0123",
  },
  PT: latam({
    postalPlaceholder: "1000-001",
    postalFormats: ["0000-000"],
    stateLabel: L("Distrito", "District", "Distrito"),
    phonePlaceholder: "912 345 678",
  }),
  ES: latam({
    postalPlaceholder: "28001",
    postalFormats: ["00000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "612 34 56 78",
  }),
  GB: latam({
    postalPlaceholder: "SW1A 1AA",
    stateLabel: L("Condado", "County", "Condado"),
    phonePlaceholder: "7400 123456",
  }),
  DE: latam({
    postalPlaceholder: "10115",
    postalFormats: ["00000"],
    phonePlaceholder: "1512 3456789",
  }),
  FR: latam({
    postalPlaceholder: "75001",
    postalFormats: ["00000"],
    phonePlaceholder: "6 12 34 56 78",
  }),
  IT: latam({
    postalPlaceholder: "00118",
    postalFormats: ["00000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "312 345 6789",
  }),
  IE: latam({
    postalPlaceholder: "D02 X285",
    stateLabel: L("Condado", "County", "Condado"),
    phonePlaceholder: "85 012 3456",
  }),
  CH: latam({
    postalPlaceholder: "8001",
    postalFormats: ["0000"],
    stateLabel: L("Cantão", "Canton", "Cantón"),
    phonePlaceholder: "78 123 45 67",
  }),
  NL: latam({
    postalPlaceholder: "1012 AB",
    postalFormats: ["0000 AA"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "6 12345678",
  }),
  BE: latam({
    postalPlaceholder: "1000",
    postalFormats: ["0000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "470 12 34 56",
  }),
  SE: latam({
    postalPlaceholder: "111 22",
    postalFormats: ["000 00"],
    phonePlaceholder: "70 123 45 67",
  }),
  NO: latam({
    postalPlaceholder: "0150",
    postalFormats: ["0000"],
    phonePlaceholder: "406 12 345",
  }),
  DK: latam({
    postalPlaceholder: "1050",
    postalFormats: ["0000"],
    phonePlaceholder: "32 12 34 56",
  }),
  FI: latam({
    postalPlaceholder: "00100",
    postalFormats: ["00000"],
    phonePlaceholder: "41 2345678",
  }),
  PL: latam({
    postalPlaceholder: "00-001",
    postalFormats: ["00-000"],
    phonePlaceholder: "512 345 678",
  }),
  MZ: latam({
    postalPlaceholder: "1100",
    postalFormats: ["0000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "82 123 4567",
  }),
  ZA: latam({
    postalPlaceholder: "8001",
    postalFormats: ["0000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "71 123 4567",
  }),
  AU: latam({
    postalPlaceholder: "2000",
    postalFormats: ["0000"],
    phonePlaceholder: "412 345 678",
  }),
  NZ: latam({
    postalPlaceholder: "6011",
    postalFormats: ["0000"],
    phonePlaceholder: "21 123 4567",
  }),
  JP: latam({
    postalPlaceholder: "100-0001",
    postalFormats: ["000-0000"],
    stateLabel: L("Província", "Prefecture", "Prefectura"),
    phonePlaceholder: "90 1234 5678",
  }),
  KR: latam({
    postalPlaceholder: "03187",
    postalFormats: ["00000"],
    phonePlaceholder: "10 1234 5678",
  }),
  CN: latam({
    postalPlaceholder: "100000",
    postalFormats: ["000000"],
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "131 2345 6789",
  }),
  IN: latam({
    postalPlaceholder: "110001",
    postalFormats: ["000000"],
    phonePlaceholder: "81234 56789",
  }),
  SG: latam({
    postalPlaceholder: "018956",
    postalFormats: ["000000"],
    phonePlaceholder: "8123 4567",
  }),
  IL: latam({
    postalPlaceholder: "6100000",
    postalFormats: ["0000000"],
    phonePlaceholder: "50 234 5678",
  }),
  AO: latam({
    postalLabel: L("Código Postal (Opcional)", "Postal Code (Optional)", "Código Postal (Opcional)"),
    postalPlaceholder: "0000",
    postalRequired: false,
    stateLabel: L("Província", "Province", "Provincia"),
    phonePlaceholder: "923 123 456",
  }),
  AE: latam({
    postalLabel: L("Código Postal (Opcional)", "Postal Code (Optional)", "Código Postal (Opcional)"),
    postalPlaceholder: "00000",
    postalRequired: false,
    stateLabel: L("Emirado", "Emirate", "Emirato"),
    phonePlaceholder: "50 123 4567",
  }),
};

export const COUNTRY_GROUPS: CountryGroup[] = [
  {
    id: "americas",
    label: L("Américas", "Americas", "Américas"),
    countries: [
      { code: "BR", label: L("Brasil", "Brazil", "Brasil") },
      { code: "US", label: L("Estados Unidos", "United States", "Estados Unidos") },
      { code: "MX", label: L("México", "Mexico", "México") },
      { code: "AR", label: L("Argentina", "Argentina", "Argentina") },
      { code: "CL", label: L("Chile", "Chile", "Chile") },
      { code: "CO", label: L("Colômbia", "Colombia", "Colombia") },
      { code: "PE", label: L("Peru", "Peru", "Perú") },
      { code: "UY", label: L("Uruguai", "Uruguay", "Uruguay") },
      { code: "PY", label: L("Paraguai", "Paraguay", "Paraguay") },
      { code: "BO", label: L("Bolívia", "Bolivia", "Bolivia") },
      { code: "EC", label: L("Equador", "Ecuador", "Ecuador") },
      { code: "VE", label: L("Venezuela", "Venezuela", "Venezuela") },
      { code: "CR", label: L("Costa Rica", "Costa Rica", "Costa Rica") },
      { code: "PA", label: L("Panamá", "Panama", "Panamá") },
      { code: "DO", label: L("República Dominicana", "Dominican Republic", "República Dominicana") },
      { code: "GT", label: L("Guatemala", "Guatemala", "Guatemala") },
      { code: "CA", label: L("Canadá", "Canada", "Canadá") },
    ],
  },
  {
    id: "europe",
    label: L("Europa", "Europe", "Europa"),
    countries: [
      { code: "PT", label: L("Portugal", "Portugal", "Portugal") },
      { code: "ES", label: L("Espanha", "Spain", "España") },
      { code: "GB", label: L("Reino Unido", "United Kingdom", "Reino Unido") },
      { code: "DE", label: L("Alemanha", "Germany", "Alemania") },
      { code: "FR", label: L("França", "France", "Francia") },
      { code: "IT", label: L("Itália", "Italy", "Italia") },
      { code: "IE", label: L("Irlanda", "Ireland", "Irlanda") },
      { code: "CH", label: L("Suíça", "Switzerland", "Suiza") },
      { code: "NL", label: L("Países Baixos", "Netherlands", "Países Bajos") },
      { code: "BE", label: L("Bélgica", "Belgium", "Bélgica") },
      { code: "SE", label: L("Suécia", "Sweden", "Suecia") },
      { code: "NO", label: L("Noruega", "Norway", "Noruega") },
      { code: "DK", label: L("Dinamarca", "Denmark", "Dinamarca") },
      { code: "FI", label: L("Finlândia", "Finland", "Finlandia") },
      { code: "PL", label: L("Polônia", "Poland", "Polonia") },
    ],
  },
  {
    id: "other",
    label: L("Outros", "Other", "Otros"),
    countries: [
      { code: "AO", label: L("Angola", "Angola", "Angola") },
      { code: "MZ", label: L("Moçambique", "Mozambique", "Mozambique") },
      { code: "ZA", label: L("África do Sul", "South Africa", "Sudáfrica") },
      { code: "AU", label: L("Austrália", "Australia", "Australia") },
      { code: "NZ", label: L("Nova Zelândia", "New Zealand", "Nueva Zelanda") },
      { code: "JP", label: L("Japão", "Japan", "Japón") },
      { code: "KR", label: L("Coreia do Sul", "South Korea", "Corea del Sur") },
      { code: "CN", label: L("China", "China", "China") },
      { code: "IN", label: L("Índia", "India", "India") },
      { code: "SG", label: L("Singapura", "Singapore", "Singapur") },
      { code: "AE", label: L("Emirados Árabes", "United Arab Emirates", "Emiratos Árabes") },
      { code: "IL", label: L("Israel", "Israel", "Israel") },
    ],
  },
];

const FALLBACK = latam();

export function regionProfile(country: string): RegionProfile {
  return PROFILES[country.toUpperCase()] ?? FALLBACK;
}

export function defaultCountry(lang: Lang): string {
  if (lang === "en") return "US";
  if (lang === "es") return "MX";
  return "BR";
}

/** Campo do código postal conforme o país: limites, teclado e se é obrigatório. */
export function postalField(country: string) {
  const { postalFormats: formats, postalRequired } = regionProfile(country);
  return {
    required: postalRequired,
    minLength: formats ? formats[0].length : 2,
    maxLength: formats ? formats[formats.length - 1].length : 16,
    inputMode: formats?.every((format) => !format.includes("A")) ? ("numeric" as const) : undefined,
  };
}

/** US/CA: número de apto é opcional — o backend exige `number`, então enviamos n/a. */
export function submitStreetNumber(country: string, number: string): string {
  const trimmed = number.trim();
  if (trimmed) return trimmed;
  return regionProfile(country).numberRequired ? "" : "n/a";
}
