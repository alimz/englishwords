import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, Navigate } from "react-router";
import { z } from "zod";
import { api } from "../api/client";
import { Brand } from "../app/layout";
import { sessionKey, sessionOptions } from "../app/queries";
import desk from "../assets/study-desk.webp";
import { Button } from "../components/ui/button";
import { ErrorState, Loading } from "../components/feedback";

const credentialFields = {
  email: z.string().trim().min(1, "Enter your email address.").max(254),
  password: z.string().min(1, "Enter your password.").max(512),
};
const loginSchema = z.object(credentialFields);
const registerSchema = z
  .object({
    ...credentialFields,
    email: z
      .string()
      .trim()
      .max(254)
      .pipe(z.email({ error: "Enter a valid email address." })),
    fullname: z.string().trim().min(3, "Enter at least 3 characters.").max(100),
    password: z.string().min(12, "Use at least 12 characters.").max(128),
    confirmation: z.string().min(1, "Confirm your password."),
  })
  .refine((value) => value.password === value.confirmation, {
    message: "Passwords do not match.",
    path: ["confirmation"],
  });

type Fields = z.infer<typeof loginSchema> & {
  fullname?: string;
  confirmation?: string;
};

function AuthForm({ registerAccount }: { registerAccount: boolean }) {
  const client = useQueryClient();
  const session = useQuery(sessionOptions);
  const schema = registerAccount ? registerSchema : loginSchema;
  const form = useForm<Fields>({ resolver: zodResolver(schema) });
  const errors = form.formState.errors;
  const mutation = useMutation({
    mutationFn: async (fields: Fields) => {
      if (registerAccount) {
        const { fullname, email, password } = registerSchema.parse(fields);
        return api.register({ fullname, email, password });
      }
      return api.login(loginSchema.parse(fields));
    },
    onSuccess: (user) => client.setQueryData(sessionKey, user),
  });

  if (session.data) return <Navigate to="/" replace />;

  const title = registerAccount ? "Create your account" : "Log in";
  return (
    <main className="auth-page">
      <div className="auth-content">
        <Brand />
        <section className="auth-form">
          <h1>{title}</h1>
          <p>Study English vocabulary with Persian translations.</p>
          {session.isPending ? (
            <Loading rows={2} label="Checking your session" />
          ) : (
            <form
              noValidate
              onSubmit={form.handleSubmit((fields) => mutation.mutate(fields))}
              className="form-stack"
            >
              {registerAccount && (
                <div className="form-field">
                  <label htmlFor="fullname">Full name</label>
                  <input
                    id="fullname"
                    autoComplete="name"
                    aria-invalid={Boolean(errors.fullname)}
                    aria-describedby={
                      errors.fullname ? "fullname-error" : undefined
                    }
                    {...form.register("fullname")}
                  />
                  {errors.fullname && (
                    <span className="field-error" id="fullname-error">
                      {errors.fullname.message}
                    </span>
                  )}
                </div>
              )}
              <div className="form-field">
                <label htmlFor="email">Email</label>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  aria-invalid={Boolean(errors.email)}
                  aria-describedby={errors.email ? "email-error" : undefined}
                  {...form.register("email")}
                />
                {errors.email && (
                  <span className="field-error" id="email-error">
                    {errors.email.message}
                  </span>
                )}
              </div>
              <div className="form-field">
                <label htmlFor="password">Password</label>
                <input
                  id="password"
                  type="password"
                  autoComplete={
                    registerAccount ? "new-password" : "current-password"
                  }
                  aria-invalid={Boolean(errors.password)}
                  aria-describedby={
                    errors.password
                      ? "password-error"
                      : registerAccount
                        ? "password-hint"
                        : undefined
                  }
                  {...form.register("password")}
                />
                {errors.password ? (
                  <span className="field-error" id="password-error">
                    {errors.password.message}
                  </span>
                ) : (
                  registerAccount && (
                    <span className="hint" id="password-hint">
                      At least 12 characters
                    </span>
                  )
                )}
              </div>
              {registerAccount && (
                <div className="form-field">
                  <label htmlFor="confirmation">Confirm password</label>
                  <input
                    id="confirmation"
                    type="password"
                    autoComplete="new-password"
                    aria-invalid={Boolean(errors.confirmation)}
                    aria-describedby={
                      errors.confirmation ? "confirmation-error" : undefined
                    }
                    {...form.register("confirmation")}
                  />
                  {errors.confirmation && (
                    <span className="field-error" id="confirmation-error">
                      {errors.confirmation.message}
                    </span>
                  )}
                </div>
              )}
              {mutation.isError && <ErrorState error={mutation.error} />}
              <Button type="submit" disabled={mutation.isPending}>
                {mutation.isPending
                  ? "Please wait…"
                  : registerAccount
                    ? "Create account"
                    : "Log in"}{" "}
                <ArrowRight size={17} aria-hidden />
              </Button>
            </form>
          )}
          <p className="auth-link">
            {registerAccount
              ? "Already have an account?"
              : "New to English Words?"}{" "}
            <Link to={registerAccount ? "/login" : "/register"}>
              {registerAccount ? "Log in" : "Create an account"}
            </Link>
          </p>
        </section>
      </div>
      <img className="auth-image" src={desk} alt="" width="800" height="534" />
    </main>
  );
}

export function Login() {
  return <AuthForm key="login" registerAccount={false} />;
}

export function Register() {
  return <AuthForm key="register" registerAccount />;
}
