import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Monitor, Moon, Sun } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, type User } from "../api/client";
import { LogoutButton } from "../app/layout";
import { notify } from "../app/notifications";
import { sessionKey, sessionOptions } from "../app/queries";
import { setTheme, themeOptions, useTheme } from "../app/theme";
import { Button } from "../components/ui/button";
import { ErrorState, Loading } from "../components/feedback";

const icons = { light: Sun, dark: Moon, system: Monitor };
const labels = { light: "Light", dark: "Dark", system: "System" };
const profileSchema = z.object({
  fullname: z.string().trim().min(3, "Enter at least 3 characters.").max(100),
});

function Profile({ user }: { user: User }) {
  const client = useQueryClient();
  const form = useForm({
    defaultValues: { fullname: user.fullname },
    resolver: zodResolver(profileSchema),
  });
  const errors = form.formState.errors;
  const save = useMutation({
    mutationFn: api.updateProfile,
    onSuccess: (updated) => {
      client.setQueryData(sessionKey, updated);
      form.reset({ fullname: updated.fullname });
      notify("Profile saved.");
    },
  });
  return (
    <form
      className="form-stack profile-form"
      noValidate
      onSubmit={form.handleSubmit((value) => save.mutate(value))}
    >
      <p>
        <strong>Email</strong> <bdi>{user.email}</bdi>
      </p>
      <div className="form-field">
        <label htmlFor="edit-fullname">Full name</label>
        <input
          id="edit-fullname"
          autoComplete="name"
          aria-invalid={Boolean(errors.fullname)}
          aria-describedby={errors.fullname ? "edit-fullname-error" : undefined}
          {...form.register("fullname")}
        />
        {errors.fullname && (
          <span className="field-error" id="edit-fullname-error">
            {errors.fullname.message}
          </span>
        )}
      </div>
      {save.isError && <ErrorState error={save.error} />}
      <Button
        type="submit"
        disabled={!form.formState.isDirty || save.isPending}
      >
        {save.isPending ? "Saving…" : "Save profile"}
      </Button>
    </form>
  );
}

export function Settings() {
  const user = useQuery(sessionOptions);
  const preference = useTheme();
  return (
    <>
      <header className="page-heading">
        <h1>Settings</h1>
        <p>Manage your account and appearance.</p>
      </header>
      <div className="settings-stack">
        <section
          className="panel settings-panel"
          aria-labelledby="profile-title"
        >
          <h2 id="profile-title">Profile</h2>
          {user.isPending && <Loading label="Loading profile" rows={2} />}
          {user.isError && (
            <ErrorState error={user.error} retry={() => void user.refetch()} />
          )}
          {user.data && <Profile key={user.data.id} user={user.data} />}
          <LogoutButton />
        </section>
        <section className="panel settings-panel">
          <fieldset>
            <legend>Appearance</legend>
            <div className="theme-options">
              {themeOptions.map((option) => {
                const Icon = icons[option];
                return (
                  <label key={option}>
                    <input
                      type="radio"
                      name="theme"
                      value={option}
                      checked={preference === option}
                      onChange={() => setTheme(option)}
                    />
                    <Icon size={20} aria-hidden />
                    {labels[option]}
                  </label>
                );
              })}
            </div>
          </fieldset>
        </section>
      </div>
    </>
  );
}
