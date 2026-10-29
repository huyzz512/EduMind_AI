"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { UiIcon } from "@/components/ui-icon";

type TopicPickerProps = {
  id: string;
  value: string;
  options: string[];
  placeholder: string;
  disabled?: boolean;
  onChange: (value: string) => void;
};

/** Native <select> popups are OS-drawn and cannot be consistently rounded.
 * This accessible listbox keeps selection, keyboard navigation and theme styling
 * within the application's control instead of applying ineffective CSS to <option>.
 */
export function TopicPicker({ id, value, options, placeholder, disabled = false, onChange }: TopicPickerProps) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const entries = useRef<Array<HTMLButtonElement | null>>([]);
  const selected = options.includes(value) ? value : "";

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);
  useEffect(() => {
    if (open) entries.current[Math.max(0, options.indexOf(selected))]?.focus();
  }, [open, selected, options]);

  function choose(next: string) {
    onChange(next);
    setOpen(false);
    trigger.current?.focus();
  }
  function keyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = options.length - 1;
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      trigger.current?.focus();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const target = event.key === "ArrowDown" ? Math.min(last, index + 1) : Math.max(0, index - 1);
      entries.current[target]?.focus();
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      entries.current[event.key === "Home" ? 0 : last]?.focus();
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  }

  return <div ref={wrap} className="edm-topic-picker relative min-w-0">
    <button id={id} ref={trigger} type="button" disabled={disabled || options.length === 0}
      aria-haspopup="listbox" aria-expanded={open} aria-controls={`${id}-options`}
      className="edm-topic-trigger flex w-full min-w-0 items-center justify-between gap-3 text-left"
      onClick={() => setOpen(o => !o)}
      onKeyDown={event => {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault(); setOpen(true);
        } else if (event.key === "Escape") { setOpen(false); }
      }}>
      <span className={`block min-w-0 flex-1 truncate ${selected ? "text-fg" : "text-muted"}`}>{selected || placeholder}</span>
      <UiIcon name="chevron-down" size={18} className={`shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`}/>
    </button>
    {open && options.length > 0 && <div id={`${id}-options`} role="listbox" aria-label="Chọn chủ đề từ tài liệu"
      className="edm-topic-menu absolute inset-x-0 top-full z-40 mt-2 max-h-72 overflow-y-auto rounded-2xl border border-line bg-surface p-2 shadow-panel">
      {options.map((option, index) => <button key={`${index}-${option}`} ref={node => { entries.current[index] = node; }}
        type="button" role="option" aria-selected={option === selected}
        onKeyDown={event => keyDown(event, index)} onClick={() => choose(option)}
        className={`edm-topic-option flex w-full items-start justify-between gap-3 rounded-xl px-3 py-2.5 text-left text-sm leading-6 transition-colors ${option === selected ? "bg-primary-soft font-semibold text-primary" : "text-fg hover:bg-surface-2"}`}>
        <span className="min-w-0 break-words">{option}</span>
        {option === selected && <UiIcon name="check" size={16} className="mt-1 shrink-0"/>}
      </button>)}
    </div>}
  </div>;
}
