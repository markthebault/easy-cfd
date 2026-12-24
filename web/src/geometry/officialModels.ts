import { gt4rs, GT4RS_FILE, GT4RS_PAINT } from "./gt4rs";
import { porsche911, PORSCHE911_FILE, PORSCHE911_PAINT } from "./porsche911";
import type { RawMesh } from "./model";

export type OfficialModelId = "gt4rs" | "porsche911";

export interface OfficialModel {
  id: OfficialModelId;
  make: string;
  titlePrefix: string;
  titleEmphasis: string;
  shortLabel: string;
  file: string;
  paint: string;
  accent: string;
  poster: string;
  hasWing: boolean;
  testId: string;
  load: (wing: boolean) => Promise<(RawMesh & { base: boolean })[]>;
}

/** Ready-to-use models committed under assets/models/ and served from web/public/. */
export const OFFICIAL_MODELS: readonly OfficialModel[] = [
  {
    id: "gt4rs",
    make: "Porsche",
    titlePrefix: "718 Cayman",
    titleEmphasis: "GT4 RS",
    shortLabel: "718 GT4 RS",
    file: GT4RS_FILE,
    paint: GT4RS_PAINT,
    accent: "#ff875c",
    poster: "gt4rs/preview.webp",
    hasWing: true,
    testId: "try-gt4rs",
    load: (wing) => gt4rs(wing),
  },
  {
    id: "porsche911",
    make: "Porsche",
    titlePrefix: "911",
    titleEmphasis: "Turbo S",
    shortLabel: "911 Turbo S",
    file: PORSCHE911_FILE,
    paint: PORSCHE911_PAINT,
    accent: "#a9c8ea",
    poster: "porsche911/preview.webp",
    hasWing: false,
    testId: "try-porsche911",
    load: () => porsche911(),
  },
];

export const DEFAULT_OFFICIAL_MODEL: OfficialModelId = "gt4rs";

const byId = new Map<OfficialModelId, OfficialModel>(OFFICIAL_MODELS.map(m => [m.id, m]));
const files = new Set<string>(OFFICIAL_MODELS.map(m => m.file));

export function isOfficialModelId(model?: string): model is OfficialModelId {
  return !!model && byId.has(model as OfficialModelId);
}

export function officialModel(id: OfficialModelId): OfficialModel {
  return byId.get(id)!;
}

export function isOfficialModelFile(file: string): boolean {
  return files.has(file);
}
