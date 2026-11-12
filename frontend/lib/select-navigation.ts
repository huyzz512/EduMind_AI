/** Shared listbox navigation, including Vietnamese typeahead and disabled items. */
export type SelectOption = { value: string; label: string; description?: string; disabled?: boolean };

export function nextEnabled(options: readonly SelectOption[], current: number, direction: 1 | -1): number {
  for (let step = 1; step <= options.length; step++) {
    const index = (current + direction * step + options.length) % options.length;
    if (!options[index]?.disabled) return index;
  }
  return -1;
}

export function searchOption(options: readonly SelectOption[], text: string, current: number): number {
  const normalize = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .toLocaleLowerCase("vi").replace(/đ/g, "d");
  const exact = (value: string) => value.normalize("NFC").toLocaleLowerCase("vi");
  const query = exact(text);
  const repeated = query.length > 1 && [...query].every(char => char === query[0]);
  const needle = repeated ? query[0] : query;
  const start = query.length === 1 || repeated ? current + 1 : Math.max(0, current);
  // Prefer accents the user typed; fall back to accent-insensitive matching.
  for (const fold of [exact, normalize]) {
    for (let step = 0; step < options.length; step++) {
      const index = (start + step + options.length) % options.length;
      if (!options[index].disabled && fold(options[index].label).startsWith(fold(needle))) return index;
    }
  }
  return -1;
}

export function selectPosition(rect: {left: number; top: number; bottom: number; width: number},
  viewportWidth: number, viewportHeight: number) {
  const margin = 12, gap = 8;
  const width = Math.min(Math.max(rect.width, 180), Math.max(1, viewportWidth - margin * 2));
  const below = viewportHeight - rect.bottom - margin, above = rect.top - margin;
  const placement = below >= Math.min(240, above) ? "bottom" : "top";
  return { left: Math.max(margin, Math.min(rect.left, viewportWidth - width - margin)), width,
    top: placement === "bottom" ? rect.bottom + gap : rect.top - gap,
    maxHeight: Math.max(44, Math.min(320, (placement === "bottom" ? below : above) - gap)), placement };
}
