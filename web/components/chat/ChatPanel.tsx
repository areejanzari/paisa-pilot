"use client";

import { useEffect, useRef, useState } from "react";
import { Notice } from "@/components/ui/Notice";
import { apiSend } from "@/lib/client";
import type { ChatReply } from "@/lib/types";
import { useChat } from "./ChatProvider";
import { FactSuggestion } from "./FactSuggestion";
import { checkQuestion } from "./question";
import styles from "./chat.module.css";

const NOT_AVAILABLE = "The chat isn't available right now.";
// Word for word from chat.py PRIVACY_NOTE.
const PRIVACY_NOTE =
  "Chats are logged to improve answers. Phone numbers, UPI ids and account numbers are hidden.";

/** One question and what came back: the reply, or the words to show when it failed. */
type Turn = { id: number; question: string; reply?: ChatReply; error?: string };

/** The chat, sliding in from the right. Mounted once for the whole site; it stays mounted while
 * closed, so the conversation lasts until "New chat" or a page reload. */
export function ChatPanel() {
  const chat = useChat();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const running = useRef(false); // set at once, before React re-renders with `busy`
  const nextId = useRef(0);
  // Not state: the Ask box can send between an answer landing and the next render, and must
  // already see the new id then.
  const conversationId = useRef<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const thread = useRef<HTMLDivElement>(null);

  function send(question: string): boolean {
    if (running.current) return false;
    running.current = true;
    setBusy(true);
    const id = nextId.current++;
    setTurns((all) => [...all, { id, question }]);
    void apiSend<ChatReply>("POST", "/chat", {
      question,
      conversation_id: conversationId.current,
    }).then((result) => {
      if (result.ok) conversationId.current = result.data.conversation_id;
      const done = result.ok
        ? { reply: result.data }
        : { error: result.status === 502 || result.status === 503 ? NOT_AVAILABLE : result.detail };
      setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...done } : turn)));
      running.current = false;
      setBusy(false);
    });
    return true;
  }

  // How the header's Ask box reaches this panel (always the latest `send`).
  const { setAsker } = chat;
  useEffect(() => {
    setAsker(send);
    return () => setAsker(null);
  });

  // Focus moves into the panel when it opens.
  useEffect(() => {
    if (chat.open) input.current?.focus();
  }, [chat.open]);

  // Escape closes the panel wherever the focus is, even after it fell out of the panel, unless
  // a part of the page has already used it (an Ask confirm, a picker dialog). React's own
  // handlers run first: they sit on the root element, below `document`.
  const { open, close } = chat;
  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" && !e.defaultPrevented) close();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, close]);

  function focusQuestion() {
    input.current?.focus();
  }

  // The newest message stays in view.
  useEffect(() => {
    const box = thread.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [turns]);

  function newChat() {
    setTurns([]);
    conversationId.current = null;
    setError(null);
    focusQuestion();
  }

  return (
    <aside
      className={styles.panel}
      role="dialog"
      aria-labelledby="chat-title"
      hidden={!chat.open}
    >
      <div className={styles.top}>
        <h2 id="chat-title" className={`h ${styles.title}`}>
          Ask about your money
        </h2>
        <button type="button" className={styles.small} disabled={busy} onClick={newChat}>
          New chat
        </button>
        <button type="button" className={styles.small} onClick={chat.close}>
          Close
        </button>
      </div>

      <div className={styles.thread} ref={thread} aria-live="polite">
        {turns.length === 0 && (
          <p className={styles.hint}>Ask how much you spent, what is due, or what is left.</p>
        )}
        {turns.map((turn) => (
          <div key={turn.id} className={styles.turn}>
            <p className={styles.question}>{turn.question}</p>
            {turn.reply === undefined && turn.error === undefined && (
              <p className={styles.working}>Working on it…</p>
            )}
            {turn.error !== undefined && <p className={styles.error}>{turn.error}</p>}
            {turn.reply !== undefined &&
              (turn.reply.status === "limit_reached" ? (
                <Notice>{turn.reply.answer}</Notice>
              ) : (
                <>
                  <p className={styles.answer}>{turn.reply.answer}</p>
                  {turn.reply.memory_suggestion !== null && (
                    <FactSuggestion
                      suggestion={turn.reply.memory_suggestion}
                      onDone={focusQuestion}
                    />
                  )}
                </>
              ))}
          </div>
        ))}
      </div>

      <form
        className={styles.follow}
        onSubmit={(e) => {
          e.preventDefault();
          const checked = checkQuestion(text);
          setError(checked.error);
          if (checked.question !== null && send(checked.question)) setText("");
          focusQuestion(); // the Ask button is disabled while busy, which would drop the focus
        }}
      >
        <label htmlFor="chat-question" className="sr-only">
          Ask another question
        </label>
        <input
          id="chat-question"
          ref={input}
          type="text"
          className={styles.followInput}
          placeholder="Ask another question"
          autoComplete="off"
          enterKeyHint="send"
          value={text}
          aria-invalid={error !== null}
          aria-describedby={error === null ? undefined : "chat-question-error"}
          onChange={(e) => {
            setText(e.target.value);
            if (error !== null) setError(null);
          }}
        />
        <button type="submit" className="btn" disabled={busy}>
          {busy ? "Working…" : "Ask"}
        </button>
        {error !== null && (
          <p id="chat-question-error" className={styles.boxError} role="alert">
            {error}
          </p>
        )}
        <p className={styles.privacy}>{PRIVACY_NOTE}</p>
      </form>
    </aside>
  );
}
