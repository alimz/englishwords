import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, Plus } from "lucide-react";
import { Link, useParams } from "react-router";
import { api, type Unit } from "../api/client";
import { notify } from "../app/notifications";
import { booksKey, invalidateLearning, unitsKey } from "../app/queries";
import { Button } from "../components/ui/button";
import { EmptyState, ErrorState, Loading } from "../components/feedback";

function UnitCard({ unit }: { unit: Unit }) {
  const client = useQueryClient();
  const selection = useMutation({
    mutationFn: (selected: boolean) =>
      api.selectUnit(unit.book_id, unit.unit_id, selected),
    onSuccess: (updated) => {
      notify(
        `Unit ${updated.unit_id} ${updated.selected ? "selected" : "deselected"}.`,
      );
      client.setQueryData<Unit[]>([...unitsKey, unit.book_id], (current) =>
        current?.map((row) =>
          row.unit_id === updated.unit_id ? updated : row,
        ),
      );
      void invalidateLearning(client);
    },
  });
  const current = unit;
  return (
    <article
      className={`panel unit-card ${current.selected ? "is-selected" : ""}`}
    >
      <div className="unit-title">
        <h3>Unit {current.unit_id}</h3>
        {current.selected && (
          <span className="selected-indicator">
            <Check size={14} aria-hidden /> Selected
          </span>
        )}
      </div>
      <p>
        {current.word_count} {current.word_count === 1 ? "word" : "words"}
        {current.selected && ` · ${current.learned_count} learned`}
      </p>
      {current.selected && current.selected_count < current.word_count && (
        <p className="hint">{current.selected_count} in your Magnets</p>
      )}
      <progress
        aria-label={`Unit ${current.unit_id} words learned`}
        value={current.learned_count}
        max={Math.max(current.word_count, 1)}
      />
      <div className="unit-actions">
        <Button
          className="grow"
          variant={current.selected ? "outline" : "primary"}
          size="small"
          aria-label={`${current.selected ? "Deselect" : "Select"} unit ${current.unit_id}`}
          disabled={selection.isPending}
          onClick={() => selection.mutate(!current.selected)}
        >
          {!current.selected && <Plus size={16} aria-hidden />}
          {selection.isPending
            ? "Saving…"
            : current.selected
              ? "Deselect unit"
              : "Select unit"}
        </Button>
        <Button asChild variant="outline" size="small">
          <Link
            to={`/vocabulary?scope=all&book=${current.book_id}&unit=${current.unit_id}`}
            aria-label={`Browse words in unit ${current.unit_id}`}
          >
            Words
          </Link>
        </Button>
      </div>
      {selection.isError && <ErrorState error={selection.error} />}
    </article>
  );
}

export function Books() {
  const { book } = useParams();
  const books = useQuery({
    queryKey: booksKey,
    queryFn: ({ signal }) => api.books(signal),
  });
  const currentBook = book ? Number(book) : books.data?.[0]?.id;
  const units = useQuery({
    queryKey: [...unitsKey, currentBook],
    queryFn: ({ signal }) => api.units(currentBook ?? 0, signal),
    enabled:
      currentBook !== undefined &&
      Boolean(books.data?.some(({ id }) => id === currentBook)),
  });

  return (
    <>
      <header className="page-heading">
        <h1>Books &amp; units</h1>
        <p>Select a unit to add its words to your Magnets.</p>
      </header>
      {books.isPending && <Loading label="Loading books" />}
      {books.isError && (
        <ErrorState error={books.error} retry={() => void books.refetch()} />
      )}
      {books.data?.length === 0 && (
        <EmptyState title="No books available">
          <p>The vocabulary catalog is empty.</p>
        </EmptyState>
      )}
      {books.data && books.data.length > 0 && (
        <>
          <nav className="book-links" aria-label="Books">
            {books.data.map((item) => (
              <Link
                key={item.id}
                className="book-link"
                to={`/books/${item.id}`}
                aria-current={currentBook === item.id ? "page" : undefined}
              >
                <BookOpen size={22} aria-hidden />
                <span>
                  Book {item.id}
                  <small>
                    {item.unit_count} {item.unit_count === 1 ? "unit" : "units"}
                  </small>
                </span>
              </Link>
            ))}
          </nav>
          {currentBook !== undefined &&
          books.data.some(({ id }) => id === currentBook) ? (
            <section aria-labelledby="units-title">
              <h2 className="section-title" id="units-title">
                Book {currentBook} units
              </h2>
              {units.isPending && <Loading label="Loading units" />}
              {units.isError && (
                <ErrorState
                  error={units.error}
                  retry={() => void units.refetch()}
                />
              )}
              {units.data?.length === 0 && (
                <EmptyState title="No units in this book" />
              )}
              {units.data && (
                <div className="unit-grid">
                  {units.data.map((unit) => (
                    <UnitCard unit={unit} key={unit.unit_id} />
                  ))}
                </div>
              )}
            </section>
          ) : (
            <EmptyState title="Book not found">
              <Link to="/books">Go to the first book</Link>
            </EmptyState>
          )}
        </>
      )}
    </>
  );
}
