import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/*
 * dateo SideSheet: details, quick edits and guided tasks slide in from the
 * right over the list (sheet-w 560px, full width on phones). Built on the
 * native <dialog>, so focus is trapped and Escape closes it.
 */
export function SideSheet({
  open,
  onClose,
  title,
  description,
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      aria-labelledby="sheet-title"
      className={cn(
        "m-0 ml-auto h-full max-h-none w-[var(--sheet-w)] max-w-full bg-card p-0 text-foreground shadow-lg",
        "backdrop:bg-[var(--scrim)]",
      )}
    >
      <div className="flex h-full flex-col">
        <header className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div>
            <h2 id="sheet-title" className="type-object-title">
              {title}
            </h2>
            {description && <p className="mt-0.5 type-caption text-muted-foreground">{description}</p>}
          </div>
          <Button variant="ghost" size="icon-sm" aria-label="Close" title="Close" onClick={onClose}>
            <X aria-hidden />
          </Button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex justify-end gap-2 border-t border-border bg-muted px-5 py-3">{footer}</footer>}
      </div>
    </dialog>
  );
}

/** A small confirmation dialog for destructive or long-running actions. */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  danger = false,
  busy = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
      aria-labelledby="confirm-title"
      className="w-[28rem] max-w-[calc(100%-2rem)] rounded-lg bg-card p-0 text-foreground shadow-lg backdrop:bg-[var(--scrim)]"
    >
      <div className="flex flex-col gap-3 p-5">
        <h2 id="confirm-title" className="type-section-title">
          {title}
        </h2>
        <div className="text-muted-foreground">{children}</div>
        <div className="mt-2 flex justify-end gap-2">
          <Button onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant={danger ? "danger-outline" : "primary"} onClick={onConfirm} disabled={busy}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </dialog>
  );
}
