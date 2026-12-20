interface Suggestion {
  topic: string;
  question: string;
}

const SUGGESTIONS: Suggestion[] = [
  { topic: "GenAI", question: "Explain how RAG works and its main components" },
  { topic: "LLMs", question: "What is KV cache and why does it help inference?" },
  { topic: "System design", question: "What are the most common GenAI system design questions?" },
  { topic: "Architecture", question: "What is the saga pattern and when should I use it?" },
  { topic: ".NET", question: "Explain SOLID principles with examples" },
  { topic: "Behavioural", question: "What are common behavioural interview questions and how do I answer them?" },
];

interface Props {
  onPick: (question: string) => void;
  disabled: boolean;
}

export default function Welcome({ onPick, disabled }: Props) {
  return (
    <div className="welcome">
      <h2>What do you want to prepare today?</h2>
      <p>
        Ask anything about your interview material. Answers come only from your uploaded documents, with the
        sources shown underneath.
      </p>

      <div className="suggestions">
        {SUGGESTIONS.map((s) => (
          <button key={s.question} type="button" className="suggestion" disabled={disabled} onClick={() => onPick(s.question)}>
            <span className="suggestion-topic">{s.topic}</span>
            <span className="suggestion-question">{s.question}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
