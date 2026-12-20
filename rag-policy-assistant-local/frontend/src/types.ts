export interface Citation {
  document_name: string | null;
  section: string | null;
  page_number: number | null;
  version: string | null;
}

export interface Message {
  id: string;
  role: "user" | "assistant" | "error";
  content: string;
  citations?: Citation[];
  createdAt: number;
}

export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  createdAt: number;
  updatedAt: number;
}
