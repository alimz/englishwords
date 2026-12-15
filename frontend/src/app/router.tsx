import { Button } from "../components/ui/button";
import { Link, type RouteObject } from "react-router";
import { Loading, RouteError } from "../components/feedback";
import { AppLayout } from "./layout";

export const routes: RouteObject[] = [
  {
    errorElement: <RouteError />,
    hydrateFallbackElement: (
      <div className="initial-state">
        <Loading label="Loading application" />
      </div>
    ),
    children: [
      {
        path: "login",
        lazy: async () => ({
          Component: (await import("../features/auth")).Login,
        }),
      },
      {
        path: "register",
        lazy: async () => ({
          Component: (await import("../features/auth")).Register,
        }),
      },
      {
        element: <AppLayout />,
        children: [
          {
            index: true,
            lazy: async () => ({
              Component: (await import("../features/dashboard")).Dashboard,
            }),
          },
          {
            path: "books/:book?",
            lazy: async () => ({
              Component: (await import("../features/books")).Books,
            }),
          },
          {
            path: "vocabulary",
            lazy: async () => ({
              Component: (await import("../features/vocabulary")).Vocabulary,
            }),
          },
          {
            path: "vocabulary/:wordId",
            lazy: async () => ({
              Component: (await import("../features/word-details")).WordDetails,
            }),
          },
          {
            path: "study/:sessionId?",
            lazy: async () => ({
              Component: (await import("../features/study")).Study,
            }),
          },
          {
            path: "progress",
            lazy: async () => ({
              Component: (await import("../features/progress")).Progress,
            }),
          },
          {
            path: "settings",
            lazy: async () => ({
              Component: (await import("../features/settings")).Settings,
            }),
          },
          {
            path: "*",
            element: (
              <section className="initial-state">
                <h1>Page not found</h1>
                <Button asChild variant="outline">
                  <Link to="/">Return to overview</Link>
                </Button>
              </section>
            ),
          },
        ],
      },
    ],
  },
];
