/** Page links only select a bounded page of the already authorized document. */
export function readerPageFromSearch(search: string, pageTotal: number): number | null {
  const value = new URLSearchParams(search).get("page");
  if (!value || !/^[1-9][0-9]{0,6}$/.test(value)) return null;
  return Math.min(Math.max(1, pageTotal), Number(value));
}
