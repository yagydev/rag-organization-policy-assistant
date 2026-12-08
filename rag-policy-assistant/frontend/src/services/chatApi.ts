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

export async function sendChatMessage(
  query: string,
  accessToken: string,
): Promise<ChatResponse> {
  if (!accessToken) {
    throw new Error("Authentication token is missing.");
  }

  try {
    const response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${accessToken}`,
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
        // Keep the default error message.
      }

      throw new Error(detail);
    }

    return await response.json();
  } catch (error) {
    if (error instanceof Error) {
      throw error;
    }

    throw new Error("Unable to connect to the policy assistant.");
  }
}
