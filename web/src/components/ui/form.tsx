import * as React from "react";
import { cn } from "@/lib/utils";

/* dateo FormField: label above, help or error below; controls are control-h tall with a control-border. */

export function Field({
  id,
  label,
  help,
  error,
  children,
}: {
  id: string;
  label: string;
  help?: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="type-label">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="type-caption text-danger">
          {error}
        </p>
      ) : (
        help && (
          <p id={`${id}-help`} className="type-caption text-muted-foreground">
            {help}
          </p>
        )
      )}
    </div>
  );
}

const control =
  "w-full rounded-md border border-input bg-card px-2.5 type-body text-foreground placeholder:text-subtle-foreground disabled:opacity-50 aria-[invalid=true]:border-danger";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => <input ref={ref} className={cn(control, "h-[var(--control-h)]", className)} {...props} />,
);
Input.displayName = "Input";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => <textarea ref={ref} className={cn(control, "min-h-20 py-1.5", className)} {...props} />,
);
Textarea.displayName = "Textarea";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => <select ref={ref} className={cn(control, "h-[var(--control-h)]", className)} {...props} />,
);
Select.displayName = "Select";

export function Checkbox({ id, label, help, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { id: string; label: string; help?: string }) {
  return (
    <div className="flex items-start gap-2">
      <input id={id} type="checkbox" className="mt-0.5 size-4 rounded-sm accent-[var(--brand)]" {...props} />
      <div>
        <label htmlFor={id} className="type-label">
          {label}
        </label>
        {help && <p className="type-caption text-muted-foreground">{help}</p>}
      </div>
    </div>
  );
}
