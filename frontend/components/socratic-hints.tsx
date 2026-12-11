"use client";

import { useState } from "react";

/** Guided self-questioning uses only the public stem. No answer key or paid call. */
export function SocraticHints({ question }: { question: string }) {
  const [step, setStep] = useState(0);
  const hints = [
    `Đề bài “${question}” đang yêu cầu xác định khái niệm, điều kiện hay mối quan hệ nào? Hãy diễn đạt lại bằng lời của bạn.`,
    "Với từng phương án, bạn có thể nêu một điều kiện cần để phương án đó đúng không? Chú ý từ phủ định, phạm vi và đơn vị trong đề.",
    "Nếu có hai phương án gần giống nhau, điểm khác biệt quyết định là gì? Bạn sẽ kiểm tra định nghĩa hoặc công thức nào trong tài liệu trước khi chọn?",
  ];
  return <div className="space-y-2 rounded-xl border border-primary/25 bg-primary-soft p-3 text-sm">
    <button type="button" className="btn-secondary text-xs" disabled={step === hints.length} onClick={() => setStep(value => Math.min(hints.length, value + 1))}>Gợi ý từng bước (Socratic){step ? ` · ${step}/${hints.length}` : ""}</button>
    {step > 0 && <div className="space-y-2" aria-live="polite">{hints.slice(0, step).map((hint, index) => <p key={index}>{index + 1}. {hint}</p>)}<p className="text-xs text-muted">Gợi ý để bạn tự suy luận trước khi chọn đáp án.</p></div>}
  </div>;
}
