import { useEffect, useRef, useState } from "react";

const MAX_LENGTH = 2000;

interface Props {
  onSend: (text: string) => void;
  isLoading: boolean;
  focusKey?: string | null;
}

export default function Composer({ onSend, isLoading, focusKey }: Props) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [value]);

  useEffect(() => {
    if (!isLoading) ref.current?.focus();
  }, [isLoading, focusKey]);

  const submit = () => {
    const text = value.trim();
    if (!text || isLoading) return;
    onSend(text);
    setValue("");
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="composer-wrap">
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <textarea
          ref={ref}
          value={value}
          rows={1}
          maxLength={MAX_LENGTH}
          placeholder="Ask a question about your documents..."
          aria-label="Your question"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button type="submit" className="send" disabled={!value.trim() || isLoading} aria-label="Send">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 19V5M5 12l7-7 7 7" />
          </svg>
        </button>
      </form>
      <p className="composer-hint">
        <span>Enter to send, Shift+Enter for a new line</span>
        {value.length > MAX_LENGTH * 0.8 && (
          <span className="counter">
            {value.length}/{MAX_LENGTH}
          </span>
        )}
      </p>
    </div>
  );
}
