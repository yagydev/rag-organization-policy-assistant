import type { Citation } from "../types";
import { ACCESS_REVOKED_EVENT, clearAccessCode, getAccessCode } from "./auth";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export interface ChatResponse {
  query: string;
  answer: string;
  citations: Citation[];
}

export class ApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

function messageForStatus(status: number, detail?: string): string {
  if (status === 401) return "Your access code was rejected. Please enter it again.";
  if (status === 429) return detail || "You're asking too fast. Wait a few seconds and try again.";
  if (status >= 500) return "The server hit a problem while answering. Please try again in a moment.";
  return detail || "Something went wrong with that request.";
}

export async function sendChatMessage(query: string, signal?: AbortSignal): Promise<ChatResponse> {
  const apiKey = getAccessCode();

  if (!apiKey) {
    window.dispatchEvent(new Event(ACCESS_REVOKED_EVENT));
    throw new ApiError("Please enter your access code to continue.", 401);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({ query }),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError("Can't reach the server. Make sure the backend is running, then retry.");
  }

  if (!response.ok) {
    let detail: string | undefined;
    try {
      const data = await response.json();
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // body wasn't JSON
    }
    if (response.status === 401) {
      clearAccessCode();
      window.dispatchEvent(new Event(ACCESS_REVOKED_EVENT));
    }
    throw new ApiError(messageForStatus(response.status, detail), response.status);
  }

  return response.json();
}

export async function verifyAccessCode(code: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/auth/check`, {
      headers: { Authorization: `Bearer ${code}` },
    });
  } catch {
    throw new ApiError("Can't reach the server. Make sure the backend is running, then retry.");
  }

  if (response.status === 401 || response.status === 403) throw new ApiError("That access code isn't correct.", 401);
  if (response.status === 429) throw new ApiError("Too many attempts. Wait a minute and try again.", 429);
  if (!response.ok) throw new ApiError("The server couldn't check the code. Try again shortly.", response.status);
}

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, { signal: AbortSignal.timeout(75000) });
    return response.ok;
  } catch {
    return false;
  }
}
