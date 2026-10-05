import { LEGACY_NAMES } from "@/lib/legacy-names";

const CODE = /^[a-z][a-z0-9_]*$/;

/** Original (Spanish) wording of an English API code: the screens keep the names people know. */
export function original(code: string): string {
  return (CODE.test(code) && LEGACY_NAMES[code]) || code;
}

/** A code shown to people: original wording, with spaces. */
export const legible = (code: string) => original(code).replaceAll("_", " ");

/**
 * A data value: codes (alone or as a comma list) and composite keys such as `churning_customer:C0013:2026-07-31`
 * in their original wording; anything else unchanged.
 */
export function originalValue(value: string): string {
  const parts = value.split(", ");
  if (parts.every((p) => CODE.test(p))) return parts.map(original).join(", ");
  if (value.includes(":") && CODE.test(value.split(":")[0])) return value.split(":").map(original).join(":");
  return value;
}
