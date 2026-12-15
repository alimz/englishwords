import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, BookOpen, Check, Eye } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, type Rating, type Word } from "../api/client";
import {
  invalidateLearning,
  progressOptions,
  queueKey,
  updateMagnet,
} from "../app/queries";
import { Button } from "../components/ui/button";
import { EmptyState, ErrorState, Loading } from "../components/feedback";
import {
  Pronunciation,
  RatingActions,
  StatusPill,
  WordText,
} from "../components/word";

const pageSize = 12;
const sessionLength = 20;
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/iu;

function StartStudy() {
  const navigate = useNavigate();
  const progress = useQuery(progressOptions);
  const start = useMutation({
    mutationFn: () => api.startStudy(sessionLength),
    onSuccess: ({ id }) => void navigate(`/study/${id}`),
  });
  return (
    <section className="panel study-start">
      <BookOpen size={28} aria-hidden />
      <h2>Start a study session</h2>
      <p>
        Reveal each word, then choose its learning status. Sessions include up
        to {sessionLength} Magnets.
      </p>
      {progress.isPending && (
        <Loading label="Loading selected vocabulary" rows={1} />
      )}
      {progress.isError && (
        <ErrorState
          error={progress.error}
          retry={() => void progress.refetch()}
        />
      )}
      {progress.data &&
        (progress.data.total > 0 ? (
          <Button onClick={() => start.mutate()} disabled={start.isPending}>
            {start.isPending ? "Starting…" : "Start session"}{" "}
            <ArrowRight size={18} aria-hidden />
          </Button>
        ) : (
          <Button asChild>
            <Link to="/books">
              Select a unit <ArrowRight size={18} aria-hidden />
            </Link>
          </Button>
        ))}
      {start.isError && <ErrorState error={start.error} />}
    </section>
  );
}

function exposureId(key: string) {
  try {
    const saved = sessionStorage.getItem(key);
    if (saved && uuid.test(saved)) return saved;
  } catch {
    // Browsers with restricted storage can still deduplicate retries during this mount.
  }
  const id = crypto.randomUUID();
  try {
    sessionStorage.setItem(key, id);
  } catch {
    // The ref keeps the ID stable for this card.
  }
  return id;
}

function StudyCard({
  word,
  sessionId,
  next,
  last,
}: {
  word: Word;
  sessionId: string;
  next: () => void;
  last: boolean;
}) {
  const [revealed, setRevealed] = useState(false);
  const [status, setStatus] = useState<Rating>();
  const client = useQueryClient();
  const revealButton = useRef<HTMLButtonElement>(null);
  const nextButton = useRef<HTMLButtonElement>(null);
  const revealContent = useRef<HTMLDivElement>(null);
  const eventId = useRef<string>(null);

  const exposure = useMutation({
    mutationFn: () => {
      if (!word.magnet?.selected) throw new Error("Missing active Magnet");
      eventId.current ??= exposureId(
        `englishwords.exposure.${sessionId}.${word.magnet.id}`,
      );
      return api.exposure(word.magnet.id, eventId.current);
    },
    onSuccess: (updated) => {
      updateMagnet(client, word.id, updated);
      setRevealed(true);
      void invalidateLearning(client);
    },
  });
  const hasSelection = Boolean(word.magnet?.selected);
  useEffect(() => {
    if (revealed) revealContent.current?.focus();
  }, [revealed]);

  useEffect(() => {
    if (status !== undefined) nextButton.current?.focus();
  }, [status]);

  useEffect(() => {
    revealButton.current?.focus();
  }, []);

  function shortcuts(event: KeyboardEvent<HTMLElement>) {
    if (
      event.defaultPrevented ||
      event.repeat ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      event.target instanceof HTMLInputElement ||
      event.target instanceof HTMLTextAreaElement ||
      event.target instanceof HTMLSelectElement ||
      (event.target instanceof HTMLElement && event.target.isContentEditable)
    )
      return;
    if (event.key.toLowerCase() === "r" && !revealed && hasSelection) {
      event.preventDefault();
      revealButton.current?.click();
    }
    if (event.key.toLowerCase() === "n" && status !== undefined) {
      event.preventDefault();
      nextButton.current?.click();
    }
  }

  return (
    <article className="panel study-card" onKeyDown={shortcuts}>
      <div className="study-word-header">
        <StatusPill status={status ?? word.magnet?.status_id} />
        <h2 lang="en" dir="ltr">
          {word.word_en ?? `Word ${word.id}`}
        </h2>
        <Pronunciation word={word} />
      </div>
      {!hasSelection ? (
        <div className="study-next">
          <p>This word’s unit is no longer selected.</p>
          <Button onClick={next}>
            {last ? "Finish session" : "Next word"}{" "}
            <ArrowRight size={18} aria-hidden />
          </Button>
        </div>
      ) : revealed ? (
        <div
          className="study-answer"
          ref={revealContent}
          tabIndex={-1}
          aria-label="Word meaning"
        >
          <WordText word={word} />
          <RatingActions word={word} onRated={setStatus} />
          {status && (
            <Button ref={nextButton} onClick={next} aria-keyshortcuts="N">
              {last ? "Finish session" : "Next word"}{" "}
              <ArrowRight size={18} aria-hidden />
            </Button>
          )}
        </div>
      ) : (
        <div className="study-next">
          <Button
            ref={revealButton}
            onClick={() => exposure.mutate()}
            disabled={exposure.isPending}
            aria-keyshortcuts="R"
          >
            <Eye size={18} aria-hidden />{" "}
            {exposure.isPending ? "Revealing…" : "Reveal word"}
          </Button>
          <p className="keyboard-hint">
            Press <kbd>R</kbd> to reveal
          </p>
          {exposure.isError && <ErrorState error={exposure.error} />}
        </div>
      )}
    </article>
  );
}

function StudySession({ id }: { id: string }) {
  const [params, setParams] = useSearchParams();
  const requested = Number(params.get("step") ?? 1);
  const step =
    Number.isInteger(requested) &&
    requested > 0 &&
    requested <= sessionLength + 1
      ? requested
      : 1;
  const page = Math.ceil(Math.min(step, sessionLength) / pageSize);
  const queue = useQuery({
    queryKey: [...queueKey, id, page],
    queryFn: ({ signal }) => api.queue(id, page, pageSize, signal),
  });
  const total = queue.data?.total ?? 0;
  const item = queue.data?.items[(step - 1) % pageSize];

  if (queue.isPending) return <Loading label="Loading your study session" />;
  if (queue.isError)
    return (
      <>
        <ErrorState error={queue.error} retry={() => void queue.refetch()} />
        <Button asChild variant="outline">
          <Link to="/study">Return to study</Link>
        </Button>
      </>
    );
  if (total === 0)
    return (
      <EmptyState title="No words in this session">
        <Link to="/books">Select a unit</Link>
      </EmptyState>
    );
  if (step > total)
    return (
      <section className="panel study-start">
        <Check size={30} aria-hidden />
        <h2>Session complete</h2>
        <p>Review your learning history on the progress page.</p>
        <div className="flex flex-wrap justify-center gap-3">
          <Button asChild>
            <Link to="/progress">View progress</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/study">New session</Link>
          </Button>
        </div>
      </section>
    );
  if (!item)
    return (
      <EmptyState title="This word is unavailable">
        <Link to="/study">Return to study</Link>
      </EmptyState>
    );

  return (
    <div className="study-session">
      <div className="session-progress">
        <span aria-live="polite">
          Word {step} of {total}
        </span>
        <Link to="/study">End session</Link>
        <progress aria-label="Session progress" value={step - 1} max={total} />
      </div>
      <StudyCard
        key={item.id}
        word={item}
        sessionId={id}
        last={step === total}
        next={() => setParams({ step: String(step + 1) }, { replace: true })}
      />
    </div>
  );
}

export function Study() {
  const { sessionId } = useParams();
  return (
    <div className="study-layout">
      <header className="page-heading">
        <h1>Study</h1>
        <p>Practice your selected vocabulary.</p>
      </header>
      {sessionId ? (
        uuid.test(sessionId) ? (
          <StudySession key={sessionId} id={sessionId} />
        ) : (
          <EmptyState title="Study session not found">
            <Link to="/study">Start a new session</Link>
          </EmptyState>
        )
      ) : (
        <StartStudy />
      )}
    </div>
  );
}
