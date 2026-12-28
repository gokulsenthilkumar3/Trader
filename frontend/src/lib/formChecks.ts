/** Light client-side checks that mirror the server rules; the server stays the authority. Each returns "" when fine. */
export const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function emailError(v: string): string {
  return v.trim() === "" || EMAIL_RE.test(v.trim()) ? "" : "Enter a valid email address.";
}

export function httpsUrlError(v: string): string {
  if (v.trim() === "") return "Enter the webhook URL.";
  try {
    return new URL(v.trim()).protocol === "https:" ? "" : "The URL must start with https://.";
  } catch {
    return "Enter a full URL such as https://hooks.company.example/trade.";
  }
}

export function cronError(v: string): string {
  return v.trim().split(/\s+/).length === 5 ? "" : "Use five fields, for example 0 9 * * 1.";
}

export const NOTE_MIN = 10;
export function noteError(v: string): string {
  return v.trim().length >= NOTE_MIN ? "" : `Write at least ${NOTE_MIN} characters.`;
}
