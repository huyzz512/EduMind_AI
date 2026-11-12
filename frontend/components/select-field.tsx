"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { UiIcon } from "@/components/ui-icon";
import { nextEnabled, searchOption, selectPosition, type SelectOption } from "@/lib/select-navigation";

type SelectFieldProps = {
  id?: string; label: string; value: string; options: readonly SelectOption[];
  onChange: (value: string) => void; placeholder?: string; disabled?: boolean;
  className?: string; describedBy?: string;
};

/** The popup lives outside scrolling/clipped cards and shares the app's theme. */
export function SelectField({ id: suppliedId, label, value, options, onChange, placeholder = "Chọn một mục",
  disabled = false, className = "", describedBy }: SelectFieldProps) {
  const generatedId = useId();
  const id = suppliedId ?? `select-${generatedId}`;
  const trigger = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const optionRefs = useRef<Array<HTMLDivElement | null>>([]);
  const [open, setOpen] = useState(false);
  const [activeValue, setActiveValue] = useState<string | null>(null);
  const [position, setPosition] = useState<ReturnType<typeof selectPosition> | null>(null);
  const typeahead = useRef({ text: "", time: 0 });
  const selected = options.find(option => option.value === value);
  const first = options.findIndex(option => !option.disabled);
  const unavailable = disabled || first === -1;
  const activeMatch = options.findIndex(option => option.value === activeValue && !option.disabled);
  const active = activeMatch === -1 ? first : activeMatch;
  const expanded = open && !unavailable;

  function close(restoreFocus = false) {
    setOpen(false); typeahead.current.text = "";
    if (restoreFocus) trigger.current?.focus();
  }
  function openAt(index?: number) {
    if (unavailable) return;
    const selectedIndex = options.findIndex(option => option.value === value && !option.disabled);
    setActiveValue(options[index ?? (selectedIndex === -1 ? first : selectedIndex)]?.value ?? null);
    setPosition(null); setOpen(true);
  }
  function choose(index: number) {
    if (!options[index] || options[index].disabled) return;
    close(true);
    if (options[index].value !== value) onChange(options[index].value);
  }

  useEffect(() => { if (unavailable) setOpen(false); }, [unavailable]);
  useLayoutEffect(() => {
    if (!expanded) return;
    const update = () => {
      if (trigger.current) setPosition(selectPosition(trigger.current.getBoundingClientRect(),
        document.documentElement.clientWidth, window.innerHeight));
    };
    update(); list.current?.focus({ preventScroll: true });
    // Touch browsers may focus the trigger as a default action after click.
    const focusFrame = requestAnimationFrame(() => list.current?.focus({ preventScroll: true }));
    const outside = (event: PointerEvent) => {
      if (!trigger.current?.contains(event.target as Node) && !popup.current?.contains(event.target as Node)) close();
    };
    const scroll = (event: Event) => { if (!popup.current?.contains(event.target as Node)) update(); };
    const blur = () => close();
    const observer = new ResizeObserver(update);
    if (trigger.current) observer.observe(trigger.current);
    document.addEventListener("pointerdown", outside);
    window.addEventListener("resize", update); window.addEventListener("scroll", scroll, true);
    window.addEventListener("blur", blur); window.visualViewport?.addEventListener("resize", update);
    return () => {
      cancelAnimationFrame(focusFrame); observer.disconnect(); document.removeEventListener("pointerdown", outside);
      window.removeEventListener("resize", update); window.removeEventListener("scroll", scroll, true);
      window.removeEventListener("blur", blur); window.visualViewport?.removeEventListener("resize", update);
    };
  }, [expanded]);
  useLayoutEffect(() => {
    if (expanded) optionRefs.current[active]?.scrollIntoView({ block: "nearest" });
  }, [expanded, active, activeValue, position?.width, position?.maxHeight]);

  function keyboard(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape") { event.preventDefault(); close(true); }
    else if (event.key === "Tab") {
      // Resume native Tab order at the trigger rather than the portal at the end of body.
      close(true);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault(); if (expanded) choose(active); else openAt();
    } else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      const target = event.key === "Home" ? first : event.key === "End" ? nextEnabled(options, 0, -1)
        : nextEnabled(options, active, event.key === "ArrowDown" ? 1 : -1);
      if (!expanded) openAt(event.key === "Home" || event.key === "End" ? target
        : selected ? undefined : event.key === "ArrowUp" ? nextEnabled(options, 0, -1) : first);
      else setActiveValue(options[target]?.value ?? null);
    } else if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault(); const now = Date.now();
      const text = now - typeahead.current.time < 650 ? typeahead.current.text + event.key : event.key;
      typeahead.current = { text, time: now };
      const target = searchOption(options, text, expanded ? active : options.findIndex(option => option.value === value));
      if (target !== -1) { if (!expanded) openAt(target); else setActiveValue(options[target].value); }
    }
  }

  return <div className={`edm-select-field min-w-0 ${className}`}>
    <button id={id} ref={trigger} type="button" className="edm-select-trigger" disabled={unavailable}
      aria-label={`${label}: ${selected?.label ?? placeholder}`} aria-haspopup="listbox" aria-expanded={expanded}
      aria-controls={expanded ? `${id}-options` : undefined} aria-describedby={describedBy}
      onKeyDown={keyboard} onClick={() => expanded ? close(true) : openAt()}>
      <span className={`min-w-0 flex-1 truncate ${selected ? "text-fg" : "text-muted"}`}>{selected?.label ?? placeholder}</span>
      <UiIcon name="chevron-down" size={18} className={`shrink-0 text-muted transition-transform ${expanded ? "rotate-180" : ""}`}/>
    </button>
    {expanded && createPortal(<div ref={popup} className="edm-select-popover" data-placement={position?.placement}
      style={{ left: position?.left ?? 0, top: position?.top ?? 0, width: position?.width,
        visibility: position ? "visible" : "hidden", transform: position?.placement === "top" ? "translateY(-100%)" : undefined }}>
      <div ref={list} id={`${id}-options`} role="listbox" tabIndex={-1} aria-label={label}
        aria-activedescendant={active === -1 ? undefined : `${id}-option-${active}`}
        className="edm-select-options" style={{ maxHeight: position ? position.maxHeight - 10 : 310 }}
        onKeyDown={keyboard} onBlur={event => {
          if (!popup.current?.contains(event.relatedTarget as Node) && event.relatedTarget !== trigger.current) close();
        }}>
        {options.map((option, index) => <div id={`${id}-option-${index}`} key={option.value}
          ref={node => { optionRefs.current[index] = node; }} role="option" aria-selected={option.value === value}
          aria-disabled={option.disabled || undefined} data-active={index === active}
          className="edm-select-option" onPointerMove={() => { if (!option.disabled) setActiveValue(option.value); }}
          onPointerDown={event => event.preventDefault()} onClick={() => choose(index)}>
          <span className="min-w-0 flex-1"><span className="block break-words">{option.label}</span>
            {option.description && <span className="mt-0.5 block text-xs font-normal text-muted">{option.description}</span>}</span>
          {option.value === value && <UiIcon name="check" size={17} className="mt-0.5 shrink-0 text-primary"/>}
        </div>)}
      </div>
    </div>, document.body)}
  </div>;
}
