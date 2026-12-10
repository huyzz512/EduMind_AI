/** Schedule the next read only after the previous read settles. No paid POST retries. */
export function startVisiblePolling(read: () => Promise<void>, delayMs: number): () => void {
  let stopped = false;
  let running = false;
  let timer: ReturnType<typeof setTimeout>;
  const schedule = () => { if (!stopped) timer = setTimeout(() => { void tick(); }, delayMs); };
  const tick = async () => {
    if (stopped || running) return;
    clearTimeout(timer);
    if (document.visibilityState !== "visible") return;
    running = true;
    try { await read(); }
    catch { /* The caller displays errors; a failed GET must not stop later polls. */ }
    finally { running = false; schedule(); }
  };
  const onVisibility = () => {
    clearTimeout(timer);
    if (document.visibilityState === "visible") void tick();
  };
  document.addEventListener("visibilitychange", onVisibility);
  schedule();
  return () => {
    stopped = true;
    clearTimeout(timer);
    document.removeEventListener("visibilitychange", onVisibility);
  };
}
