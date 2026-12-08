interface ChatMessageProps {
  role: "user" | "assistant";
  content: string;
}

function ChatMessage({ role, content }: ChatMessageProps) {
  const isUser = role === "user";

  return (
    <div className={`chat-message ${isUser ? "user-message" : "assistant-message"}`}>
      <div className="message-role">{isUser ? "You" : "Policy Assistant"}</div>
      <div className="message-content">{content}</div>
    </div>
  );
}

export default ChatMessage;
