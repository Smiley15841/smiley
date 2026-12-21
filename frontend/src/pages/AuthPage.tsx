import { useState, type FormEvent } from "react";
import { ArrowRight, Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { SmileyMark } from "../components/layout/SmileyMark";

export function AuthPage() {
  const { signIn, signUp } = useAuth();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "signin") {
        const res = await signIn(trimmedEmail, password);
        if (res.error) setError(res.error);
      } else {
        const res = await signUp(trimmedEmail, password);
        if (res.error) {
          setError(res.error);
        } else if (res.needsConfirmation) {
          setNotice("Account created. Check your inbox to confirm your email before signing in.");
        }
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col justify-between px-4 py-8 sm:px-8">
      <div className="mx-auto w-full max-w-md flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <SmileyMark className="h-6 w-6 text-forest" />
          <span className="font-editorial text-xl font-medium">Smiley</span>
        </div>
        <span className="text-xs uppercase tracking-[0.12em] text-ash">Personal Command Centre</span>
      </div>

      <div className="mx-auto w-full max-w-md my-10">
        <div className="rounded-lg border border-rule bg-surface p-7 sm:p-8 shadow-[0_1px_3px_rgba(20,21,20,0.04)]">
          <h1 className="font-editorial text-3xl font-normal text-ink">
            {mode === "signin" ? "Welcome back." : "Establish your workspace."}
          </h1>
          <p className="mt-2 text-sm text-graphite leading-relaxed">
            {mode === "signin"
              ? "Sign in to review today's priorities, project milestones, and pending approvals."
              : "Create your private account. All projects, tasks, and logs are isolated with Row Level Security."}
          </p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="email" className="block text-xs font-medium text-graphite mb-1.5">
                Email address
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink placeholder:text-ash focus:border-forest focus:bg-surface focus:outline-none focus:ring-2 focus:ring-forest/15"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-xs font-medium text-graphite mb-1.5">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete={mode === "signin" ? "current-password" : "new-password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="w-full rounded-md border border-rule bg-paper px-3 py-2 text-sm text-ink placeholder:text-ash focus:border-forest focus:bg-surface focus:outline-none focus:ring-2 focus:ring-forest/15"
              />
            </div>

            {error ? (
              <div
                role="alert"
                className="rounded-md border border-crimson/25 bg-crimson-tint px-3 py-2 text-xs text-crimson"
              >
                {error}
              </div>
            ) : null}

            {notice ? (
              <div
                role="status"
                className="rounded-md border border-forest/25 bg-forest-tint px-3 py-2 text-xs text-forest"
              >
                {notice}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-forest px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-forest-soft disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-forest/50"
            >
              <span>
                {submitting
                  ? mode === "signin"
                    ? "Signing in..."
                    : "Creating account..."
                  : mode === "signin"
                    ? "Sign in"
                    : "Create account"}
              </span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="mt-6 border-t border-rule pt-4 flex items-center justify-between text-xs text-graphite">
            <span>{mode === "signin" ? "New to Smiley?" : "Already have an account?"}</span>
            <button
              type="button"
              onClick={() => {
                setMode(mode === "signin" ? "signup" : "signin");
                setError(null);
                setNotice(null);
              }}
              className="font-medium text-forest hover:underline focus:outline-none"
            >
              {mode === "signin" ? "Create account" : "Sign in instead"}
            </button>
          </div>
        </div>

        <div className="mt-4 flex items-center justify-center gap-4 text-[11px] text-ash">
          <span className="inline-flex items-center gap-1">
            <Lock className="h-3 w-3" /> Supabase Auth
          </span>
          <span className="inline-flex items-center gap-1">
            <ShieldCheck className="h-3 w-3" /> Approval-based autonomy
          </span>
        </div>
      </div>

      <div className="mx-auto w-full max-w-md text-center text-[11px] text-ash">
        Smiley operates strictly on your explicit approvals.
      </div>
    </div>
  );
}
