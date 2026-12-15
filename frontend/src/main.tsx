import "@fontsource-variable/dm-sans";
import "@fontsource-variable/fraunces";
import "@fontsource-variable/vazirmatn";
import "./styles/app.css";
import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router";
import { createQueryClient, forgetSession } from "./app/queries";
import { routes } from "./app/router";
import { initializeTheme } from "./app/theme";

initializeTheme();
const queryClient = createQueryClient();
window.addEventListener("englishwords:session-expired", () =>
  forgetSession(queryClient),
);
const router = createBrowserRouter(routes);

const root = document.getElementById("root");
if (!root) throw new Error("Missing application root element");
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
