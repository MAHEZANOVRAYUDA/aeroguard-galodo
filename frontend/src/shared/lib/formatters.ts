import { HAZARD_CLASSES } from "../../entities/mission/types";

export const SHORT_LABEL_BY_CLASS: Record<string, string> = Object.fromEntries(
  HAZARD_CLASSES.map((c) => [c.key, c.shortLabel])
);

export function formatArea(areaM2: number): string {
  return `${areaM2.toLocaleString("id-ID", { maximumFractionDigits: 1 })} m²`;
}
