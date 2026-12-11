"use client";

import { useId } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

const selectCls =
  "h-8 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50";

export function Field({
  label, value, onChange, type = "text", disabled, hint, multiline, required, placeholder, className, maxLength,
}: {
  label: string;
  value: string | number | null | undefined;
  onChange: (v: string) => void;
  type?: string;
  disabled?: boolean;
  hint?: string;
  multiline?: boolean;
  required?: boolean;
  placeholder?: string;
  className?: string;
  maxLength?: number;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>
        {label}
        {required && <span aria-hidden className="text-destructive"> *</span>}
      </Label>
      {multiline ? (
        <Textarea id={id} value={value ?? ""} onChange={(e) => onChange(e.target.value)} disabled={disabled}
                  required={required} placeholder={placeholder} maxLength={maxLength} aria-describedby={hint ? hintId : undefined} rows={4} />
      ) : (
        <Input id={id} type={type} value={value ?? ""} onChange={(e) => onChange(e.target.value)} disabled={disabled}
               required={required} placeholder={placeholder} maxLength={maxLength} aria-describedby={hint ? hintId : undefined} />
      )}
      {hint && <p id={hintId} className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function SelectField({
  label, value, onChange, options, disabled, className, hint,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
  disabled?: boolean;
  className?: string;
  hint?: string;
}) {
  const id = useId();
  return (
    <div className={cn("space-y-1.5", className)}>
      <Label htmlFor={id}>{label}</Label>
      <select id={id} className={selectCls} value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function NativeSelect(props: React.ComponentProps<"select">) {
  return <select {...props} className={cn(selectCls, props.className)} />;
}

export function CheckField({ label, checked, onChange, disabled }: { label: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  const id = useId();
  return (
    <div className="flex items-center gap-2">
      <input id={id} type="checkbox" className="size-4 accent-[#111827]" checked={checked} disabled={disabled}
             onChange={(e) => onChange(e.target.checked)} />
      <Label htmlFor={id} className="font-normal">{label}</Label>
    </div>
  );
}

/** Empty strings become null so optional backend fields are cleared, not set to "". */
export function nullify<T extends Record<string, unknown>>(o: T): T {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(o)) out[k] = v === "" ? null : v;
  return out as T;
}
