import { UiIcon } from "@/components/ui-icon";

export function ErrorMessage({ message }: { message: string | null }) {
  if (!message) return null;
  return <div role="alert" className="flex items-start gap-2.5 rounded-xl border border-danger/40 bg-danger-soft px-4 py-3 text-sm leading-6 text-fg">
    <UiIcon name="info" size={19} className="mt-0.5 shrink-0 text-danger"/>
    <span>{message}</span>
  </div>;
}
