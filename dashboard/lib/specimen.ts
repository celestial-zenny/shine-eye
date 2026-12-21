// Which address the overview's letter-comb shows. Only a confirmed fake is ever shown by name: an
// address nobody has reviewed may be a false alarm (on the live feed, the first flags all were).

export type SpecimenRow = { domain: string; masked?: boolean; status: string; first_seen: string };

/** Made up for the picture; `.example` is reserved (RFC 2606), so it can never be a real website. */
export const EXAMPLE_DOMAIN = "inecnigerla-pvc.example";

const CONFIRMED = new Set(["confirmed", "reported", "down"]);

export function isConfirmed(row: { status: string; masked?: boolean }): boolean {
  return CONFIRMED.has(row.status) && row.masked !== true;
}

/** The newest confirmed fake, or the made-up example when there is none. */
export function pickSpecimen<T extends SpecimenRow>(
  rows: T[],
): { row: T; example: false } | { row: { domain: string; first_seen: string }; example: true } {
  const confirmed = rows.filter(isConfirmed).sort((a, b) => b.first_seen.localeCompare(a.first_seen));
  if (confirmed.length) return { row: confirmed[0], example: false };
  return { row: { domain: EXAMPLE_DOMAIN, first_seen: "" }, example: true };
}
