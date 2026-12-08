const API_BASE_URL = "http://localhost:8000";

export interface ChatResponse {
  query: string;
  answer: string;
  citations: Array<{
    document_name: string | null;
    section: string | null;
    page_number: number | null;
    version: string | null;
  }>;
  results: Array<Record<string, unknown>>;
  context: string;
}

export async function sendChatMessage(query: string): Promise<ChatResponse> {
  const apiKey = import.meta.env.VITE_API_SECRET_KEY;

  if (!apiKey) {
    throw new Error("VITE_API_SECRET_KEY is not configured.");
  }

  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify({ query }),
  });

  if (!response.ok) {
    let detail = "Unable to process your request.";
    try {
      const errorData = await response.json();
      if (typeof errorData.detail === "string") {
        detail = errorData.detail;
      }
    } catch {
      // keep default
    }
    throw new Error(detail);
  }

  return response.json();
}
