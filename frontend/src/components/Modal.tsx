import { useEffect, useRef, type ReactNode } from "react";
import { useToastHost } from "./Toasts";

interface ModalProps {
  open: boolean;
  onClose: () => void;
  /** While busy the dialog cannot be closed (Escape, backdrop, [data-close]). */
  busy?: boolean;
  className: string;
  labelledBy: string;
  describedBy?: string;
  role?: "dialog" | "alertdialog";
  children: ReactNode;
}

/** Native modal <dialog>; closes on [data-close] and on a backdrop click. [data-autofocus] gets the focus. */
export function Modal({ open, onClose, busy = false, className, labelledBy, describedBy, role, children }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const setToastHost = useToastHost();
  const busyRef = useRef(busy);
  busyRef.current = busy;
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
      setToastHost(dlg);
      dlg.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open, setToastHost]);

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    const onNativeClose = (): void => {
      setToastHost(null);
      onCloseRef.current();
    };
    const onCancel = (ev: Event): void => {
      if (busyRef.current) ev.preventDefault();
    };
    dlg.addEventListener("close", onNativeClose);
    dlg.addEventListener("cancel", onCancel);
    return () => {
      dlg.removeEventListener("close", onNativeClose);
      dlg.removeEventListener("cancel", onCancel);
    };
  }, [setToastHost]);

  return (
    <dialog
      ref={ref}
      className={className}
      role={role}
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      onClick={(ev) => {
        const target = ev.target;
        const closer = target === ref.current || (target instanceof Element && target.closest("[data-close]"));
        if (closer && !busyRef.current) ref.current?.close();
      }}
    >
      {children}
    </dialog>
  );
}
