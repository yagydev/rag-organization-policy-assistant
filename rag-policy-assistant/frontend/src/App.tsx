import { useState } from "react";
import { useIsAuthenticated, useMsal } from "@azure/msal-react";

import ChatInput from "./components/ChatInput";
import ChatMessage from "./components/ChatMessage";
import CitationList from "./components/CitationList";
import LoginPage from "./components/LoginPage";
import { loginRequest } from "./authConfig";
import { sendChatMessage } from "./services/chatApi";
import "./App.css";

interface Citation {
  document_name: string | null;
  section: string | null;
  page_number: number | null;
  version: string | null;
}

function App() {
  const isAuthenticated = useIsAuthenticated();
  const { instance, accounts } = useMsal();
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [citations, setCitations] = useState<Citation[]>([]);

  const currentUser = accounts[0];

  if (!isAuthenticated) {
    return <LoginPage />;
  }

  const handleLogout = async () => {
    await instance.logoutPopup({
      account: accounts[0],
    });
  };

  const getAccessToken = async (): Promise<string> => {
    if (!accounts[0]) {
      throw new Error("No authenticated user found.");
    }

    const response = await instance.acquireTokenSilent({
      ...loginRequest,
      account: accounts[0],
    });

    return response.accessToken;
  };

  const handleSend = async (query: string) => {
    setIsLoading(true);
    setError(null);

    try {
      const accessToken = await getAccessToken();
      const response = await sendChatMessage(query, accessToken);

      setAnswer(response.answer);
      setCitations(response.citations);
    } catch (err) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Unable to process your request.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>Organization Policy Assistant</h1>
        <p>Ask questions about organization policies</p>
        <div className="user-info">
          <span>{currentUser?.name ?? currentUser?.username}</span>
          <button type="button" onClick={handleLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="chat-container">
        <section className="chat-messages">
          {answer && <ChatMessage role="assistant" content={answer} />}
          {answer && citations.length > 0 && (
            <CitationList citations={citations} />
          )}
          {isLoading && (
            <div className="loading-message">Thinking...</div>
          )}
          {error && <div className="error-message">{error}</div>}
        </section>

        <ChatInput onSend={handleSend} />
      </main>
    </div>
  );
}

export default App;
