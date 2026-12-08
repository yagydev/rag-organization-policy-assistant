import { useState } from "react";
import ChatInput from "./components/ChatInput";
import ChatMessage from "./components/ChatMessage";
import CitationList from "./components/CitationList";
import { sendChatMessage } from "./services/chatApi";
import "./App.css";

interface Citation {
  document_name: string | null;
  section: string | null;
  page_number: number | null;
  version: string | null;
}

function App() {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);

  const handleSend = async (query: string) => {
    setIsLoading(true);
    setError(null);

    try {
      const response = await sendChatMessage(query);
      setAnswer(response.answer);
      setCitations(response.citations);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to process your request.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="app">
      <header className="app-header">
        <div>
          <h1>Organization Policy Assistant</h1>
          <p>Ask questions about organization policies</p>
        </div>
      </header>

      <main className="chat-container">
        <section className="chat-messages">
          {answer && <ChatMessage role="assistant" content={answer} />}
          {answer && citations.length > 0 && <CitationList citations={citations} />}
          {isLoading && <div className="loading-message">Thinking...</div>}
          {error && <div className="error-message">{error}</div>}
        </section>

        <ChatInput onSend={handleSend} />
      </main>
    </div>
  );
}

export default App;
