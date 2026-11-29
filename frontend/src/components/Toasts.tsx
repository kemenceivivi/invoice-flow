import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "./Icon";

export type ToastKind = "success" | "warning" | "danger" | "info";

const TOAST_ICON: Record<ToastKind, string> = {
  success: "circle-check",
  warning: "triangle-alert",
  danger: "circle-x",
  info: "info",
};

type ToastFn = (message: string, kind?: ToastKind, ms?: number) => void;
interface ToastApi {
  toast: ToastFn;
  /** An open modal <dialog> is in the top layer: the toasts are hosted inside it to stay visible. */
  setHost: (el: HTMLElement | null) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; message: string; kind: ToastKind }[]>([]);
  const [host, setHost] = useState<HTMLElement | null>(null);
  const nextId = useRef(0);

  const toast = useCallback<ToastFn>((message, kind = "info", ms = 5000) => {
    const id = ++nextId.current;
    setItems((list) => [...list, { id, message, kind }]);
    window.setTimeout(() => setItems((list) => list.filter((t) => t.id !== id)), ms);
  }, []);
  const api = useMemo(() => ({ toast, setHost }), [toast]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      {createPortal(
        <div className="toasts" role="status" aria-live="polite">
          {items.map((t) => (
            <div key={t.id} className={`toast toast--${t.kind}`}>
              <Icon name={TOAST_ICON[t.kind]} />
              <div>{t.message}</div>
            </div>
          ))}
        </div>,
        host ?? document.body,
      )}
    </ToastContext.Provider>
  );
}

function useToastApi(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("ToastProvider missing");
  return api;
}

export const useToast = (): ToastFn => useToastApi().toast;
export const useToastHost = (): ToastApi["setHost"] => useToastApi().setHost;
