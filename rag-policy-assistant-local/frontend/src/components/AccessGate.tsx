import { useState } from "react";
import { verifyAccessCode } from "../services/chatApi";
import { setAccessCode } from "../services/auth";

export default function AccessGate({ onUnlock }: { onUnlock: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const value = code.trim();
    if (!value || checking) return;

    setChecking(true);
    setError(null);
    try {
      await verifyAccessCode(value);
      setAccessCode(value);
      onUnlock();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't verify the code.");
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="gate">
      <form className="gate-card" onSubmit={submit}>
        <div className="brand-mark" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
          </svg>
        </div>
        <h1>Interview Prep Assistant</h1>
        <p>This assistant is private. Enter your access code to continue.</p>

        <label htmlFor="access-code" className="sr-only">
          Access code
        </label>
        <input
          id="access-code"
          type="password"
          autoComplete="current-password"
          autoFocus
          placeholder="Access code"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "access-error" : undefined}
        />
        {error && (
          <p id="access-error" className="gate-error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="gate-submit" disabled={!code.trim() || checking}>
          {checking ? "Checking..." : "Unlock"}
        </button>
      </form>
    </div>
  );
}
