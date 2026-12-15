import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Search } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, type Status, type Word } from "../api/client";
import { booksKey, unitsKey, vocabularyKey } from "../app/queries";
import { Button } from "../components/ui/button";
import {
  EmptyState,
  ErrorState,
  Loading,
  Pagination,
} from "../components/feedback";
import { statusLabels } from "../components/status";
import { BookUnit, StatusPill } from "../components/word";

function positiveInt(value: string | null, max: number) {
  const num = Number(value);
  return Number.isSafeInteger(num) && num > 0 && num <= max ? num : undefined;
}

function SearchBox({
  initialValue,
  onSearch,
}: {
  initialValue: string;
  onSearch: (q: string) => void;
}) {
  const [term, setTerm] = useState(initialValue);
  return (
    <form
      className="search-form"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(term.trim());
      }}
    >
      <label className="sr-only" htmlFor="vocabulary-search">
        Search vocabulary
      </label>
      <input
        id="vocabulary-search"
        type="search"
        placeholder="Search in English or Persian"
        dir="auto"
        maxLength={80}
        value={term}
        onChange={(event) => setTerm(event.target.value)}
      />
      <Button type="submit" variant="outline">
        <Search size={18} aria-hidden /> Search
      </Button>
    </form>
  );
}

function WordCard({
  word,
  returnSearch,
}: {
  word: Word;
  returnSearch: string;
}) {
  return (
    <article className="panel word-card">
      <div className="word-card-title">
        <h2>
          <Link
            to={`/vocabulary/${word.id}`}
            state={{ returnSearch }}
            lang="en"
            dir="ltr"
          >
            {word.word_en ?? `Word ${word.id}`}
          </Link>
        </h2>
        <ArrowUpRight size={18} aria-hidden />
      </div>
      {word.pron && (
        <p className="word-card-pron" lang="en" dir="ltr">
          {word.pron}
        </p>
      )}
      {word.word_fa && (
        <p className="word-card-persian" lang="fa" dir="rtl">
          {word.word_fa}
        </p>
      )}
      <div className="word-card-meta">
        <BookUnit word={word} />
        <StatusPill status={word.magnet?.status_id} />
      </div>
    </article>
  );
}

export function Vocabulary() {
  const [params, setParams] = useSearchParams();
  const scope = params.get("scope") === "all" ? "all" : "selected";
  const q = params.get("q")?.slice(0, 80) ?? "";
  const sort = params.get("sort") === "id" ? "id" : "word";
  const page = positiveInt(params.get("page"), 10_000) ?? 1;
  const book = positiveInt(params.get("book"), 32_767);
  const unit = positiveInt(params.get("unit"), 32_767);
  const chosenStatus = positiveInt(params.get("status"), 4);
  const allStatuses: Status[] = [1, 2, 3, 4];
  const status =
    scope === "selected"
      ? allStatuses.find((id) => id === chosenStatus)
      : undefined;
  const books = useQuery({
    queryKey: booksKey,
    queryFn: ({ signal }) => api.books(signal),
  });
  const units = useQuery({
    queryKey: [...unitsKey, book],
    queryFn: ({ signal }) => api.units(book ?? 0, signal),
    enabled: book !== undefined,
  });
  const filters = {
    q,
    sort,
    page,
    book_id: book,
    unit_id: unit,
    status_id: status,
    size: 12,
  } as const;
  const words = useQuery({
    queryKey: [...vocabularyKey, scope, filters],
    queryFn: ({ signal }) => api.words(filters, scope === "selected", signal),
    placeholderData: keepPreviousData,
  });

  function update(changes: Record<string, string>, preservePage = false) {
    const next = new URLSearchParams(params);
    if (!preservePage) next.delete("page");
    Object.entries(changes).forEach(([key, value]) =>
      value ? next.set(key, value) : next.delete(key),
    );
    setParams(next);
  }

  return (
    <>
      <header className="page-heading">
        <h1>Vocabulary</h1>
        <p>Browse words and open a Magnet to see its meaning and history.</p>
      </header>
      <div className="panel vocabulary-filters">
        <div
          className="scope-control"
          aria-label="Vocabulary source"
          role="group"
        >
          <Button
            size="small"
            variant={scope === "selected" ? "primary" : "ghost"}
            onClick={() => update({ scope: "", status: "" })}
            aria-pressed={scope === "selected"}
          >
            My Magnets
          </Button>
          <Button
            size="small"
            variant={scope === "all" ? "primary" : "ghost"}
            onClick={() => update({ scope: "all", status: "" })}
            aria-pressed={scope === "all"}
          >
            All vocabulary
          </Button>
        </div>
        <SearchBox
          initialValue={q}
          key={q}
          onSearch={(value) => update({ q: value })}
        />
        <div className="filter-fields">
          <label>
            Book
            <select
              value={book ?? ""}
              onChange={(event) =>
                update({ book: event.target.value, unit: "" })
              }
            >
              <option value="">All books</option>
              {books.data?.map(({ id }) => (
                <option key={id} value={id}>
                  Book {id}
                </option>
              ))}
            </select>
          </label>
          <label>
            Unit
            <select
              value={unit ?? ""}
              disabled={!book || units.isPending}
              onChange={(event) => update({ unit: event.target.value })}
            >
              <option value="">All units</option>
              {units.data?.map(({ unit_id }) => (
                <option key={unit_id} value={unit_id}>
                  Unit {unit_id}
                </option>
              ))}
            </select>
          </label>
          {scope === "selected" && (
            <label>
              Status
              <select
                value={status ?? ""}
                onChange={(event) => update({ status: event.target.value })}
              >
                <option value="">All statuses</option>
                {allStatuses.map((id) => (
                  <option key={id} value={id}>
                    {statusLabels[id]}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Sort by
            <select
              value={sort}
              onChange={(event) => update({ sort: event.target.value })}
            >
              <option value="word">Word A–Z</option>
              <option value="id">Catalog order</option>
            </select>
          </label>
        </div>
        {books.isError && (
          <ErrorState error={books.error} retry={() => void books.refetch()} />
        )}
        {book && units.isError && (
          <ErrorState error={units.error} retry={() => void units.refetch()} />
        )}
      </div>
      {words.isPending && <Loading label="Loading vocabulary" />}
      {words.isError && (
        <ErrorState error={words.error} retry={() => void words.refetch()} />
      )}
      {words.data && (
        <section
          className="vocabulary-results"
          aria-label="Vocabulary results"
          aria-busy={words.isFetching}
        >
          <p className="result-count" role="status">
            {words.data.total.toLocaleString("en")}{" "}
            {words.data.total === 1 ? "word" : "words"}
          </p>
          {words.data.items.length === 0 &&
            (words.data.total > 0 ? (
              <EmptyState title="No words on this page">
                <Button variant="outline" onClick={() => update({ page: "" })}>
                  First page
                </Button>
              </EmptyState>
            ) : (
              <EmptyState
                title={
                  q || book || status
                    ? "No words match these filters"
                    : scope === "selected"
                      ? "No Magnets yet"
                      : "No vocabulary available"
                }
              >
                {scope === "selected" && !q && !book && !status && (
                  <Link to="/books">Select a unit</Link>
                )}
                {(q || book || status) && (
                  <Button
                    variant="outline"
                    onClick={() =>
                      update({ q: "", book: "", unit: "", status: "" })
                    }
                  >
                    Clear filters
                  </Button>
                )}
              </EmptyState>
            ))}
          <div className="vocabulary-grid">
            {words.data.items.map((word) => (
              <WordCard
                key={word.id}
                word={word}
                returnSearch={params.toString()}
              />
            ))}
          </div>
          <Pagination
            page={words.data.page}
            size={words.data.size}
            total={words.data.total}
            onPage={(newPage) => update({ page: String(newPage) }, true)}
          />
        </section>
      )}
    </>
  );
}
