import { QueryClient, queryOptions } from "@tanstack/react-query";
import {
  api,
  ApiError,
  type Magnet,
  type Word,
  type WordPage,
} from "../api/client";

export const sessionKey = ["session"] as const;
export const booksKey = ["books"] as const;
export const unitsKey = ["units"] as const;
export const vocabularyKey = ["vocabulary"] as const;
export const wordKey = ["word"] as const;
export const progressKey = ["progress"] as const;
export const historyKey = ["history"] as const;
export const queueKey = ["queue"] as const;

export const sessionOptions = queryOptions({
  queryKey: sessionKey,
  queryFn: ({ signal }) => api.me(signal),
  staleTime: 30_000,
});

export const progressOptions = queryOptions({
  queryKey: progressKey,
  queryFn: ({ signal }) => api.progress(signal),
});

export function updateMagnet(
  client: QueryClient,
  wordId: number,
  magnet: Magnet,
) {
  client.setQueryData<Word>(
    [...wordKey, wordId],
    (word) => word && { ...word, magnet },
  );
  client.setQueriesData<WordPage>(
    { queryKey: queueKey },
    (page) =>
      page && {
        ...page,
        items: page.items.map((word) =>
          word.id === wordId ? { ...word, magnet } : word,
        ),
      },
  );
}

export function invalidateLearning(client: QueryClient) {
  return Promise.all(
    [
      booksKey,
      unitsKey,
      vocabularyKey,
      wordKey,
      progressKey,
      historyKey,
      queueKey,
    ].map((queryKey) => client.invalidateQueries({ queryKey })),
  );
}

export function forgetSession(client: QueryClient) {
  void client.cancelQueries();
  client.setQueryData(sessionKey, null);
  client.removeQueries({
    predicate: (query) => query.queryKey[0] !== sessionKey[0],
  });
}

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 20_000,
        retry: (count, error) =>
          count < 1 && (!(error instanceof ApiError) || error.status >= 500),
      },
    },
  });
}
