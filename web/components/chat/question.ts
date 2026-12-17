// The longest question POST /chat takes (chat.py ChatIn), counted in characters as Python does.
const MAX_CHARS = 500;
export const TOO_LONG = "Keep it under 500 characters.";

/** The question to send (trimmed), or why it can't be sent. An empty box sends nothing. */
export function checkQuestion(typed: string): { question: string | null; error: string | null } {
  const question = typed.trim();
  if (question === "") return { question: null, error: null };
  if (Array.from(question).length > MAX_CHARS) return { question: null, error: TOO_LONG };
  return { question, error: null };
}
