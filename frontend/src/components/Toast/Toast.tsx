import clsx from "clsx";
import { CircleCheck, Info, TriangleAlert, X } from "lucide-react";
import { Toast as RadixToast } from "radix-ui";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import "./Toast.scss";

export interface ToastOptions {
  title: string;
  description?: string;
  tone?: "neutral" | "success" | "error";
  /** One quiet follow-up button ("Undo"); the toast closes when it is pressed. */
  action?: { label: string; onClick: () => void };
}

interface ToastItem extends ToastOptions {
  id: number;
}

interface ToastApi {
  toast: (options: ToastOptions) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

let nextId = 1;

/** Errors stay long enough to read; they can be closed with the x. */
export const ERROR_TOAST_MS = 15000;

const TONE_ICON = { neutral: Info, success: CircleCheck, error: TriangleAlert } as const;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const toast = useCallback((options: ToastOptions) => {
    setItems((prev) => [...prev, { ...options, id: nextId++ }]);
  }, []);
  const api = useMemo(() => ({ toast }), [toast]);
  return (
    <ToastContext.Provider value={api}>
      <RadixToast.Provider swipeDirection="right" duration={5000}>
        {children}
        {items.map((item) => (
          <RadixToast.Root
            key={item.id}
            className={clsx("toast", `toast--${item.tone ?? "neutral"}`)}
            duration={item.tone === "error" ? ERROR_TOAST_MS : undefined}
            onOpenChange={(open) => {
              if (!open) setItems((prev) => prev.filter((t) => t.id !== item.id));
            }}
          >
            {(() => {
              const Icon = TONE_ICON[item.tone ?? "neutral"];
              return <Icon className="toast__icon" aria-hidden />;
            })()}
            <div className="toast__text">
              <RadixToast.Title className="toast__title">{item.title}</RadixToast.Title>
              {item.description && (
                <RadixToast.Description className="toast__description">{item.description}</RadixToast.Description>
              )}
            </div>
            {item.action && (
              <RadixToast.Action asChild altText={item.action.label}>
                <button type="button" className="toast__action" onClick={item.action.onClick}>
                  {item.action.label}
                </button>
              </RadixToast.Action>
            )}
            <RadixToast.Close className="toast__close" aria-label="Dismiss notification">
              <X aria-hidden className="toast__close-icon" />
            </RadixToast.Close>
          </RadixToast.Root>
        ))}
        <RadixToast.Viewport className="toast__viewport" />
      </RadixToast.Provider>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}
