/** Document processing states differ from legacy job states; the filter handles both. */
export function documentMatchesStatus(status: string, filter: string): boolean {
  if (filter === "all") return true;
  if (filter === "processed") return ["processed", "completed"].includes(status);
  if (filter === "processing") return ["processing", "queued", "running"].includes(status);
  return status === filter;
}
