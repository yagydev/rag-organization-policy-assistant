import { useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeRaw from "rehype-raw";
import rehypeSanitize from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import MermaidDiagram from "./MermaidDiagram";
import Sources from "./Sources";
import type { Message } from "../types";

interface Props {
  message: Message;
  onRetry?: () => void;
}

export default function MessageBubble({ message, onRetry }: Props) {
  const [copied, setCopied] = useState(false);

  if (message.role === "user") {
    return (
      <div className="row row-user">
        <div className="bubble bubble-user">{message.content}</div>
      </div>
    );
  }

  if (message.role === "error") {
    return (
      <div className="row">
        <div className="avatar avatar-error" aria-hidden="true">!</div>
        <div className="bubble bubble-error" role="alert">
          <p>{message.content}</p>
          {onRetry && (
            <button type="button" className="btn btn-small" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      </div>
    );
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard blocked; nothing to do
    }
  };

  return (
    <div className="row">
      <div className="avatar" aria-hidden="true">AI</div>
      <div className="assistant-body">
        <div className="bubble bubble-assistant markdown">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeRaw, rehypeSanitize]}
            components={{
              table: ({ children }) => (
                <div className="table-wrap">
                  <table>{children}</table>
                </div>
              ),
              pre: ({ children }) => {
                const el = (Array.isArray(children) ? children[0] : children) as { props?: { className?: string; children?: unknown } } | undefined;
                if (el?.props?.className && /language-mermaid/.test(el.props.className)) {
                  return <MermaidDiagram code={String(el.props.children ?? "").replace(/\n$/, "")} />;
                }
                return <pre>{children}</pre>;
              },
              a: ({ children, href }) => (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {children}
                </a>
              ),
            }}
          >
            {message.content.replace(/\s*【[^】]*】/g, "")}
          </ReactMarkdown>
        </div>
        <div className="assistant-footer">
          {message.citations && <Sources citations={message.citations} />}
          <button type="button" className="btn btn-ghost btn-small copy" onClick={copy}>
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>
    </div>
  );
}
