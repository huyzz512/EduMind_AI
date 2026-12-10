/** The deadline covers response-body parsing too. No implicit retry of mutations. */
export async function withRequestDeadline<T>(
  operation: (signal: AbortSignal) => Promise<T>,
  signal?: AbortSignal,
  timeoutMs = 30_000,
): Promise<T> {
  const controller = new AbortController();
  let expired = false;
  const abort = () => controller.abort(signal?.reason);
  if (signal?.aborted) abort();
  else signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(() => { expired = true; controller.abort(); }, timeoutMs);
  try { return await operation(controller.signal); }
  catch (error) {
    if (expired && !signal?.aborted) {
      const timeout = new Error("Yêu cầu mất quá nhiều thời gian. Hãy làm mới trạng thái trước khi gửi lại; công việc đã tiếp nhận vẫn có thể đang xử lý.");
      timeout.name = "TimeoutError";
      throw timeout;
    }
    throw error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}
