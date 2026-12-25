import { useEffect, useState } from "react";
import { checkHealth } from "../services/chatApi";

interface Props {
  title: string;
  onToggleSidebar: () => void;
  onLock: () => void;
}

export default function Header({ title, onToggleSidebar, onLock }: Props) {
  const [online, setOnline] = useState<boolean | null>(null);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (online !== null) {
      setSlow(false);
      return;
    }
    const t = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(t);
  }, [online]);

  useEffect(() => {
    let active = true;
    const run = async () => {
      const ok = await checkHealth();
      if (active) setOnline(ok);
    };
    void run();
    const timer = setInterval(run, 20000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const status = online === null ? (slow ? "Waking up server, up to a minute..." : "Connecting") : online ? "Online" : "Offline";

  return (
    <header className="header">
      <div className="header-left">
        <button type="button" className="icon-btn" onClick={onToggleSidebar} aria-label="Toggle sidebar" title="Toggle sidebar">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <h1 title={title}>{title}</h1>
      </div>

      <div className="header-right">
        <span className={`status status-${online === null ? "pending" : online ? "up" : "down"}`} role="status">
          <span className="status-dot" aria-hidden="true" />
          {status}
        </span>
        <button type="button" className="btn btn-ghost btn-small" onClick={onLock} title="Forget the access code on this device">
          Lock
        </button>
      </div>
    </header>
  );
}
