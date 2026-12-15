import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type User = Schemas["UserView"];
export type Unit = Schemas["UnitView"];
export type Word = Schemas["WordView"];
export type WordPage = Schemas["Page_WordView_"];
export type Magnet = Schemas["MagnetView"];
export type Status = Schemas["Status"];
export type Rating = Schemas["StatusChange"]["status_id"];
export type Progress = Schemas["ProgressView"];

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function csrfHeader() {
  const match = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("ew_csrf="));
  return { "X-CSRF-Token": match?.slice("ew_csrf=".length) ?? "" };
}

const client = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "same-origin",
  headers: { Accept: "application/json, application/problem+json" },
  fetch: (request) => fetch(request),
});

const publicAuth = new Set([
  "/api/v1/auth/me",
  "/api/v1/auth/login",
  "/api/v1/auth/register",
]);

client.use({
  async onResponse({ response, schemaPath }) {
    if (response.ok) return response;
    if (response.status === 401 && !publicAuth.has(schemaPath)) {
      window.dispatchEvent(new Event("englishwords:session-expired"));
    }
    const problem: unknown = await response.json().catch(() => undefined);
    const detail =
      problem &&
      typeof problem === "object" &&
      "detail" in problem &&
      typeof problem.detail === "string"
        ? problem.detail
        : "This request could not be completed. Please try again.";
    throw new ApiError(response.status, detail);
  },
});

async function responseData<T>(
  result: Promise<{ data?: T; response: Response }>,
): Promise<T> {
  const { data, response } = await result;
  if (data === undefined)
    throw new ApiError(
      response.status,
      "The service returned an empty response.",
    );
  return data;
}

type WordFilters = NonNullable<
  paths["/api/v1/magnets"]["get"]["parameters"]["query"]
>;

export const api = {
  me: async (signal?: AbortSignal): Promise<User | null> => {
    try {
      return await responseData(client.GET("/api/v1/auth/me", { signal }));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  },
  login: (body: Schemas["Credentials"]) =>
    responseData(client.POST("/api/v1/auth/login", { body })),
  register: (body: Schemas["Registration"]) =>
    responseData(client.POST("/api/v1/auth/register", { body })),
  logout: async () => {
    await client.POST("/api/v1/auth/logout", {
      params: { header: csrfHeader() },
    });
  },
  updateProfile: (body: Schemas["ProfileUpdate"]) =>
    responseData(
      client.PATCH("/api/v1/users/me", {
        params: { header: csrfHeader() },
        body,
      }),
    ),
  books: (signal?: AbortSignal) =>
    responseData(client.GET("/api/v1/books", { signal })),
  units: (book: number, signal?: AbortSignal) =>
    responseData(
      client.GET("/api/v1/books/{book_id}/units", {
        params: { path: { book_id: book } },
        signal,
      }),
    ),
  selectUnit: (book: number, unit: number, selected: boolean) => {
    const params = {
      header: csrfHeader(),
      path: { book_id: book, unit_id: unit },
    };
    return responseData(
      selected
        ? client.PUT("/api/v1/units/{book_id}/{unit_id}/selection", { params })
        : client.DELETE("/api/v1/units/{book_id}/{unit_id}/selection", {
            params,
          }),
    );
  },
  words: (filters: WordFilters, selectedOnly: boolean, signal?: AbortSignal) =>
    responseData(
      selectedOnly
        ? client.GET("/api/v1/magnets", { params: { query: filters }, signal })
        : client.GET("/api/v1/words", { params: { query: filters }, signal }),
    ),
  word: (word_id: number, signal?: AbortSignal) =>
    responseData(
      client.GET("/api/v1/words/{word_id}", {
        params: { path: { word_id } },
        signal,
      }),
    ),
  dictionary: (word_id: number, signal?: AbortSignal) =>
    responseData(
      client.GET("/api/v1/words/{word_id}/dictionary", {
        params: { path: { word_id } },
        signal,
      }),
    ),
  audioUrl: (id: number) => `/api/v1/words/${id}/audio`,
  status: (magnet_id: number, status: Rating) =>
    responseData(
      client.PATCH("/api/v1/magnets/{magnet_id}/status", {
        params: { header: csrfHeader(), path: { magnet_id } },
        body: { status_id: status },
      }),
    ),
  exposure: (magnet_id: number, eventId: string) =>
    responseData(
      client.POST("/api/v1/magnets/{magnet_id}/exposures", {
        params: { header: csrfHeader(), path: { magnet_id } },
        body: { event_id: eventId },
      }),
    ),
  history: (magnet_id: number, page: number, signal?: AbortSignal) =>
    responseData(
      client.GET("/api/v1/magnets/{magnet_id}/history", {
        params: { path: { magnet_id }, query: { page, size: 10 } },
        signal,
      }),
    ),
  progress: (signal?: AbortSignal) =>
    responseData(client.GET("/api/v1/progress", { signal })),
  startStudy: (limit: number) =>
    responseData(
      client.POST("/api/v1/learning/sessions", {
        params: { header: csrfHeader() },
        body: { limit },
      }),
    ),
  queue: (study_id: string, page: number, size: number, signal?: AbortSignal) =>
    responseData(
      client.GET("/api/v1/learning/sessions/{study_id}/queue", {
        params: { path: { study_id }, query: { page, size } },
        signal,
      }),
    ),
};

export function describeError(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (typeof navigator !== "undefined" && !navigator.onLine)
    return "You’re offline. Reconnect and try again.";
  return "Couldn’t connect. Check your connection and try again.";
}
