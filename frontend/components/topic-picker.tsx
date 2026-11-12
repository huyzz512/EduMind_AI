"use client";

import { SelectField } from "@/components/select-field";

type TopicPickerProps = {
  id: string; value: string; options: string[]; placeholder: string;
  disabled?: boolean; onChange: (value: string) => void;
};

/** Topics share the rounded, keyboard-accessible listbox used by all app filters. */
export function TopicPicker({ id, value, options, placeholder, disabled = false, onChange }: TopicPickerProps) {
  return <SelectField id={id} label="Chọn chủ đề từ tài liệu" value={value}
    options={[...new Set(options)].map(option => ({ value: option, label: option }))}
    placeholder={placeholder} disabled={disabled} onChange={onChange} className="edm-topic-picker"/>;
}
