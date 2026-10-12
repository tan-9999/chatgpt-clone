"use client";

import { useModels } from "@/hooks/useModels";

interface Props {
  value: string | null;
  onChange: (slug: string) => void;
  disabled?: boolean;
}

export function ModelSelect({ value, onChange, disabled }: Props) {
  const models = useModels();
  const known = value ? models.some((m) => m.slug === value) : true;

  return (
    <select
      value={value ?? ""}
      disabled={disabled || models.length === 0}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1.5 text-sm text-zinc-200 outline-none disabled:opacity-50"
    >
      {!known && value && <option value={value}>{value} (unavailable)</option>}
      {models.map((m) => (
        <option key={m.slug} value={m.slug}>
          {m.display_name}
        </option>
      ))}
    </select>
  );
}
