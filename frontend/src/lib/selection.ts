/** Immutable selection helpers (a new Set on every change so Vue sees it). */
export function togglePick(set: ReadonlySet<number>, id: number): Set<number> {
  const next = new Set(set)
  if (!next.delete(id)) next.add(id)
  return next
}
export const pickAll = (ids: readonly number[]): Set<number> => new Set(ids)
