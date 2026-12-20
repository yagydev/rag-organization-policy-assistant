import { useEffect, useRef, useState } from "react";
import AccessGate from "./components/AccessGate";
import Composer from "./components/Composer";
import Header from "./components/Header";
import MessageBubble from "./components/MessageBubble";
import Sidebar from "./components/Sidebar";
import Welcome from "./components/Welcome";
import { useConversations } from "./hooks/useConversations";
import { ACCESS_REVOKED_EVENT, clearAccessCode, getAccessCode } from "./services/auth";
import "./App.css";

const isMobile = () => window.matchMedia("(max-width: 800px)").matches;

function App() {
  const [unlocked, setUnlocked] = useState(() => Boolean(getAccessCode()));

  useEffect(() => {
    const revoke = () => setUnlocked(false);
    window.addEventListener(ACCESS_REVOKED_EVENT, revoke);
    return () => window.removeEventListener(ACCESS_REVOKED_EVENT, revoke);
  }, []);

  if (!unlocked) return <AccessGate onUnlock={() => setUnlocked(true)} />;

  return (
    <Chat
      onLock={() => {
        clearAccessCode();
        setUnlocked(false);
      }}
    />
  );
}

function Chat({ onLock }: { onLock: () => void }) {
  const chat = useConversations();
  const [sidebarOpen, setSidebarOpen] = useState(() => !isMobile());
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [chat.messages, chat.isLoading, chat.activeId]);

  const closeOnMobile = () => {
    if (isMobile()) setSidebarOpen(false);
  };

  const isEmpty = chat.messages.length === 0;

  return (
    <div className={`shell ${sidebarOpen ? "sidebar-open" : ""}`}>
      <Sidebar
        conversations={chat.conversations}
        activeId={chat.activeId}
        loadingIds={chat.loadingIds}
        open={sidebarOpen}
        onNew={() => {
          chat.newChat();
          closeOnMobile();
        }}
        onSelect={(id) => {
          chat.select(id);
          closeOnMobile();
        }}
        onDelete={chat.remove}
        onRename={chat.rename}
        onClearAll={chat.clearAll}
        onClose={() => setSidebarOpen(false)}
      />
      <div className="backdrop" onClick={() => setSidebarOpen(false)} aria-hidden="true" />

      <div className="app">
        <Header title={chat.active?.title ?? "New chat"} onToggleSidebar={() => setSidebarOpen((o) => !o)} onLock={onLock} />

        <main className="thread" aria-live="polite">
          <div className="thread-inner">
            {isEmpty && !chat.isLoading ? (
              <Welcome onPick={chat.send} disabled={chat.isLoading} />
            ) : (
              chat.messages.map((m, i) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  onRetry={m.role === "error" && i === chat.messages.length - 1 ? chat.retry : undefined}
                />
              ))
            )}

            {chat.isLoading && (
              <div className="row" aria-label="Assistant is typing">
                <div className="avatar" aria-hidden="true">AI</div>
                <div className="bubble bubble-assistant typing">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>
        </main>

        <Composer onSend={chat.send} isLoading={chat.isLoading} focusKey={chat.activeId} />
      </div>
    </div>
  );
}

export default App;
