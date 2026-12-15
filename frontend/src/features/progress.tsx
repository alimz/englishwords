import { Button } from "../components/ui/button";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";
import { Link } from "react-router";
import type { Progress as ProgressData, Unit } from "../api/client";
import { progressOptions } from "../app/queries";
import { EmptyState, ErrorState, Loading } from "../components/feedback";
import { StatusPill } from "../components/word";

export function StatusDistribution({ progress }: { progress: ProgressData }) {
  const counts = [
    { id: 1, title: "Initial", count: progress.statuses.initial },
    { id: 2, title: "Not learned", count: progress.statuses.not_learned },
    { id: 3, title: "Review", count: progress.statuses.review },
    { id: 4, title: "Learned", count: progress.statuses.learned },
  ];
  return (
    <dl className="status-distribution">
      {counts.map(({ id, title, count }) => (
        <div key={id} className={`metric metric-${id}`}>
          <dt>{title}</dt>
          <dd>{count.toLocaleString("en")}</dd>
        </div>
      ))}
    </dl>
  );
}

const date = new Intl.DateTimeFormat("en", { dateStyle: "medium" });

export function RecentActivity({ progress }: { progress: ProgressData }) {
  if (progress.recent.length === 0)
    return (
      <p className="muted recent-empty">
        Updates will appear here as you study your Magnets.
      </p>
    );
  return (
    <ul className="recent-list">
      {progress.recent.map(({ word, history }) => (
        <li key={history.id}>
          <Link to={`/vocabulary/${word.id}`} lang="en" dir="ltr">
            {word.word_en ?? `Word ${word.id}`}
          </Link>
          <StatusPill status={history.status_id} />
          {history.timestamp ? (
            <time dateTime={history.timestamp}>
              {date.format(new Date(history.timestamp))}
            </time>
          ) : (
            <span className="muted">Date unavailable</span>
          )}
        </li>
      ))}
    </ul>
  );
}

function BookProgress({ book, units }: { book: number; units: Unit[] }) {
  const selected = units.reduce(
    (total, unit) => total + unit.selected_count,
    0,
  );
  const learned = units.reduce((total, unit) => total + unit.learned_count, 0);
  return (
    <article className="panel progress-book">
      <div className="progress-book-title">
        <div>
          <h3>Book {book}</h3>
          <p>
            {learned} of {selected} selected words learned
          </p>
        </div>
        <Button asChild variant="outline" size="small">
          <Link to={`/books/${book}`}>
            View units <ArrowUpRight size={16} aria-hidden />
          </Link>
        </Button>
      </div>
      <progress
        aria-label={`Book ${book} words learned`}
        value={learned}
        max={Math.max(selected, 1)}
      />
      <ul className="progress-units">
        {units.map((unit) => (
          <li key={unit.unit_id}>
            <span>Unit {unit.unit_id}</span>
            <progress
              aria-label={`Unit ${unit.unit_id} words learned`}
              value={unit.learned_count}
              max={Math.max(unit.selected_count, 1)}
            />
            <span>
              {unit.learned_count} / {unit.selected_count} learned
            </span>
          </li>
        ))}
      </ul>
    </article>
  );
}

export function Progress() {
  const progress = useQuery(progressOptions);
  const selected =
    progress.data?.units.filter((unit) => unit.selected_count > 0) ?? [];
  const books = [...new Set(selected.map((unit) => unit.book_id))];
  return (
    <>
      <header className="page-heading">
        <h1>Progress</h1>
        <p>Learning status and history across your Magnets.</p>
      </header>
      {progress.isPending && <Loading label="Loading progress" />}
      {progress.isError && (
        <ErrorState
          error={progress.error}
          retry={() => void progress.refetch()}
        />
      )}
      {progress.data && (
        <>
          <section className="section-gap">
            <h2 className="section-title">Status distribution</h2>
            <p className="muted">
              {progress.data.total.toLocaleString("en")} selected words
            </p>
            <StatusDistribution progress={progress.data} />
          </section>
          <section className="section-gap">
            <h2 className="section-title">Book and unit progress</h2>
            {books.length === 0 && (
              <EmptyState title="No units selected">
                <Link to="/books">Browse books and units</Link>
              </EmptyState>
            )}
            <div className="stack">
              {books.map((book) => (
                <BookProgress
                  key={book}
                  book={book}
                  units={selected.filter((unit) => unit.book_id === book)}
                />
              ))}
            </div>
          </section>
          <section className="panel activity-panel">
            <h2 className="section-title">Learning history</h2>
            <p className="muted">
              {progress.data.history_count.toLocaleString("en")} recorded
              changes
            </p>
            <RecentActivity progress={progress.data} />
          </section>
        </>
      )}
    </>
  );
}
