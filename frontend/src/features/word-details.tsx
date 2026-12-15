import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { api, type Word } from "../api/client";
import { historyKey, wordKey } from "../app/queries";
import {
  EmptyState,
  ErrorState,
  Loading,
  Pagination,
} from "../components/feedback";
import {
  BookUnit,
  Pronunciation,
  RatingActions,
  StatusPill,
  WordText,
} from "../components/word";

const date = new Intl.DateTimeFormat("en", {
  dateStyle: "medium",
  timeStyle: "short",
});

function HistoryList({ magnetId }: { magnetId: number }) {
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: [...historyKey, magnetId, page],
    queryFn: ({ signal }) => api.history(magnetId, page, signal),
  });
  return (
    <section className="panel detail-history" aria-labelledby="history-title">
      <h2 id="history-title">Learning history</h2>
      {history.isPending && <Loading rows={2} label="Loading history" />}
      {history.isError && (
        <ErrorState
          error={history.error}
          retry={() => void history.refetch()}
        />
      )}
      {history.data?.items.length === 0 && (
        <p className="muted">No status changes recorded.</p>
      )}
      {history.data && (
        <>
          <ol className="history-list" aria-label="Status changes">
            {history.data.items.map((row) => (
              <li key={row.id}>
                <StatusPill status={row.status_id} />
                {row.timestamp ? (
                  <time dateTime={row.timestamp}>
                    {date.format(new Date(row.timestamp))}
                  </time>
                ) : (
                  <span className="muted">Date unavailable</span>
                )}
              </li>
            ))}
          </ol>
          <Pagination
            page={history.data.page}
            size={history.data.size}
            total={history.data.total}
            onPage={setPage}
          />
        </>
      )}
    </section>
  );
}

function Synonyms({ id }: { id: number }) {
  const dictionary = useQuery({
    queryKey: ["dictionary", id],
    queryFn: ({ signal }) => api.dictionary(id, signal),
    staleTime: 120_000,
    retry: false,
  });
  return (
    <section className="synonyms" aria-labelledby="synonyms-title">
      <h2 id="synonyms-title">Synonyms</h2>
      {dictionary.isPending && <Loading label="Loading synonyms" rows={1} />}
      {dictionary.isError && (
        <ErrorState
          error={dictionary.error}
          retry={() => void dictionary.refetch()}
        />
      )}
      {dictionary.data &&
        (!dictionary.data.available ? (
          <p className="muted">Dictionary is temporarily unavailable.</p>
        ) : dictionary.data.synonyms.length ? (
          <ul className="synonym-list">
            {dictionary.data.synonyms.map((synonym) => (
              <li key={synonym} lang="en" dir="ltr">
                {synonym}
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">No synonyms found.</p>
        ))}
    </section>
  );
}

function DetailCard({ word }: { word: Word }) {
  return (
    <section className="panel word-detail">
      <div className="word-detail-header">
        <div>
          <p className="word-location">
            <BookUnit word={word} />
          </p>
          <h1 lang="en" dir="ltr">
            {word.word_en ?? `Word ${word.id}`}
          </h1>
          <Pronunciation word={word} />
        </div>
        <StatusPill status={word.magnet?.status_id} />
      </div>
      <WordText word={word} />
      <Synonyms id={word.id} />
      {word.magnet?.selected && <RatingActions word={word} />}
      {word.book_id !== null && word.magnet && !word.magnet.selected && (
        <p className="muted">
          This Magnet is inactive.{" "}
          <Link to={`/books/${word.book_id}`}>Select its unit</Link> to study it
          again.
        </p>
      )}
      {word.book_id !== null && !word.magnet && (
        <p className="muted">
          <Link to={`/books/${word.book_id}`}>Select its unit</Link> to add this
          word to your Magnets.
        </p>
      )}
    </section>
  );
}

export function WordDetails() {
  const { wordId } = useParams();
  const id = Number(wordId);
  const location = useLocation();
  const state: unknown = location.state;
  const returnSearch =
    state &&
    typeof state === "object" &&
    "returnSearch" in state &&
    typeof state.returnSearch === "string"
      ? state.returnSearch
      : "";
  const valid = Number.isSafeInteger(id) && id > 0 && id <= 2_147_483_647;
  const word = useQuery({
    queryKey: [...wordKey, id],
    queryFn: ({ signal }) => api.word(id, signal),
    enabled: valid,
  });
  return (
    <div className="detail-layout">
      <Link
        to={{
          pathname: "/vocabulary",
          search: returnSearch ? `?${returnSearch}` : "",
        }}
        className="back-link"
      >
        <ArrowLeft size={17} aria-hidden /> Back to vocabulary
      </Link>
      {!valid ? (
        <EmptyState title="Word not found" />
      ) : (
        <>
          {word.isPending && <Loading label="Loading word details" />}
          {word.isError && (
            <ErrorState error={word.error} retry={() => void word.refetch()} />
          )}
          {word.data && (
            <>
              <DetailCard key={word.data.id} word={word.data} />
              {word.data.magnet && (
                <HistoryList
                  key={word.data.magnet.id}
                  magnetId={word.data.magnet.id}
                />
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
