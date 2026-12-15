import {
  AlertCircle,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  X,
} from "lucide-react";
import { Link, useRouteError } from "react-router";
import { useEffect, useState, type ReactNode } from "react";
import { noticeEvent } from "../app/notifications";
import { describeError } from "../api/client";
import { Button } from "./ui/button";

export function ErrorState({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  return (
    <div className="feedback error-feedback" role="alert">
      <AlertCircle size={20} aria-hidden />
      <p>{describeError(error)}</p>
      {retry && (
        <Button variant="outline" size="small" onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="feedback empty-feedback">
      <BookOpen size={24} aria-hidden />
      <div>
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function Loading({
  label = "Loading",
  rows = 3,
}: {
  label?: string;
  rows?: number;
}) {
  return (
    <div role="status" aria-label={label} className="skeleton-group">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="skeleton" aria-hidden />
      ))}
    </div>
  );
}

export function Pagination({
  page,
  size,
  total,
  onPage,
}: {
  page: number;
  size: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.ceil(total / size);
  if (pages <= 1) return null;
  return (
    <nav className="pagination" aria-label="Pagination">
      <Button
        variant="outline"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        <ChevronLeft size={16} aria-hidden /> Previous
      </Button>
      <span aria-live="polite">
        Page {page} of {pages}
      </span>
      <Button
        variant="outline"
        disabled={page >= pages}
        onClick={() => onPage(page + 1)}
      >
        Next <ChevronRight size={16} aria-hidden />
      </Button>
    </nav>
  );
}

export function ToastViewport() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    let timer: number | undefined;
    function receive(event: Event) {
      if (!(event instanceof CustomEvent) || typeof event.detail !== "string")
        return;
      window.clearTimeout(timer);
      setMessage(event.detail);
      timer = window.setTimeout(() => setMessage(""), 6000);
    }
    window.addEventListener(noticeEvent, receive);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener(noticeEvent, receive);
    };
  }, []);
  return (
    <div className="toast-region" role="status" aria-live="polite">
      {message && (
        <div className="toast">
          <Check size={18} aria-hidden />
          <p>{message}</p>
          <Button
            size="icon"
            variant="ghost"
            aria-label="Dismiss notification"
            onClick={() => setMessage("")}
          >
            <X size={17} aria-hidden />
          </Button>
        </div>
      )}
    </div>
  );
}

export function RouteError() {
  const error = useRouteError();
  return (
    <main className="initial-state">
      <h1>Page unavailable</h1>
      <ErrorState error={error} />
      <Button asChild variant="outline">
        <Link to="/">Return to overview</Link>
      </Button>
    </main>
  );
}
