"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState, type InputHTMLAttributes } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { API_URL } from "@/lib/api/client";
import { startSession } from "@/lib/auth/session";

const loginShape = z.object({
  tenant_name: z.string(),
  email: z.email("Enter your full email address."),
  password: z.string().min(1, "Enter your password."),
});
const accountShape = loginShape.extend({
  tenant_name: z.string().trim().min(2, "Enter a name of at least 2 characters."),
  password: z
    .string()
    .min(12, "Use at least 12 characters.")
    .max(128, "Use 128 characters or fewer."),
});
type Values = z.infer<typeof loginShape>;

const PROBLEMS: Record<number, string> = {
  401: "That email and password don't match. Check both and try again.",
  409: "There's already an account with this email. Sign in instead.",
  422: "The email or password isn't in a form we can accept. Check both and try again.",
  429: "Too many tries. Wait a few minutes, then try again.",
};
const OFFLINE = "Kaghaz can't be reached. Check that the app is running, then try again.";

async function post(path: string, body: unknown) {
  const response = await fetch(`${API_URL}/api/v1/auth/${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).catch(() => null);
  if (!response) throw new Error(OFFLINE);
  if (!response.ok)
    throw new Error(
      PROBLEMS[response.status] ?? "That didn't work on our side. Try again in a minute.",
    );
  return response.json() as Promise<{ access_token: string }>;
}

export function SignInForm() {
  const router = useRouter();
  const [opening, setOpening] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(opening ? accountShape : loginShape),
    defaultValues: { tenant_name: "", email: "", password: "" },
  });
  const { errors, isSubmitting } = form.formState;

  const submit = form.handleSubmit(async ({ tenant_name, email, password }) => {
    setProblem(null);
    try {
      if (opening) await post("register", { tenant_name, email, password });
      startSession((await post("login", { email, password })).access_token);
      router.push("/ask");
    } catch (error) {
      setProblem((error as Error).message);
    }
  });

  return (
    <form onSubmit={submit} noValidate className="sheet w-full max-w-lg px-6 py-10 sm:px-12">
      <h1 className="text-4xl">{opening ? "Open an account" : "Sign in"}</h1>
      <div className="mt-8 grid gap-7">
        {opening && (
          <Field
            label="Your name or business"
            autoComplete="organization"
            error={errors.tenant_name?.message}
            {...form.register("tenant_name")}
          />
        )}
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...form.register("email")}
        />
        <Field
          label={opening ? "Password, at least 12 characters" : "Password"}
          type="password"
          autoComplete={opening ? "new-password" : "current-password"}
          error={errors.password?.message}
          {...form.register("password")}
        />
      </div>
      {problem && (
        <p role="alert" className="text-ribbon mt-6 font-bold">
          {problem}
        </p>
      )}
      <button
        type="submit"
        disabled={isSubmitting}
        className="bg-carbon text-paper mt-8 min-h-12 w-full rounded-full px-6 font-bold disabled:opacity-60"
      >
        {isSubmitting ? "One moment…" : opening ? "Open account" : "Sign in"}
      </button>
      <button
        type="button"
        className="mt-3 min-h-11 underline underline-offset-4"
        onClick={() => {
          setOpening(!opening);
          setProblem(null);
          form.clearErrors();
        }}
      >
        {opening ? "I already have an account" : "I don't have an account yet"}
      </button>
    </form>
  );
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  error: string | undefined;
};

function Field({ label, error, ...input }: FieldProps) {
  const id = `sign-in-${input.name}`;
  return (
    <div>
      <label htmlFor={id} className="font-bold">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        className="border-ink aria-invalid:border-ribbon block min-h-11 w-full border-b-2 bg-transparent text-lg"
        {...input}
      />
      {error && (
        <p id={`${id}-error`} className="text-ribbon mt-1 text-sm font-bold">
          {error}
        </p>
      )}
    </div>
  );
}
