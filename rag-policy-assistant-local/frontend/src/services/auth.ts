const STORAGE_KEY = "rag-assistant-access-code";
export const ACCESS_REVOKED_EVENT = "rag-assistant-access-revoked";

export function getAccessCode(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAccessCode(code: string): void {
  try {
    localStorage.setItem(STORAGE_KEY, code);
  } catch {
    // storage unavailable: user will be asked again next visit
  }
}

export function clearAccessCode(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // nothing to clear
  }
}
