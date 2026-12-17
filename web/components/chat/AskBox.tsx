"use client";

import { useEffect, useRef, useState } from "react";
import { useChat } from "./ChatProvider";
import { checkQuestion } from "./question";
import styles from "./chat.module.css";

/** The "Ask about your money" box in the header. Enter opens the chat panel with the question
 * already sent. */
export function AskBox() {
  const chat = useChat();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const { setFocusAsk } = chat;
  useEffect(() => {
    setFocusAsk(() => input.current?.focus());
    return () => setFocusAsk(null);
  }, [setFocusAsk]);

  return (
    <form
      className={styles.askBox}
      onSubmit={(e) => {
        e.preventDefault();
        const checked = checkQuestion(text);
        setError(checked.error);
        if (checked.question !== null && chat.ask(checked.question)) setText("");
      }}
    >
      <div className={error === null ? styles.askField : `${styles.askField} ${styles.invalid}`}>
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          aria-hidden="true"
          className={styles.askIcon}
        >
          <path d="M21 12a8 8 0 0 1-11.6 7.1L4 21l1.9-5.4A8 8 0 1 1 21 12z" />
        </svg>
        <label htmlFor="ask" className="sr-only">
          Ask about your money
        </label>
        <input
          id="ask"
          ref={input}
          type="text"
          className={styles.askInput}
          placeholder="Ask about your money"
          autoComplete="off"
          enterKeyHint="send"
          value={text}
          aria-invalid={error !== null}
          aria-describedby={error === null ? undefined : "ask-error"}
          onChange={(e) => {
            setText(e.target.value);
            if (error !== null) setError(null);
          }}
        />
      </div>
      {error !== null && (
        <p id="ask-error" className={styles.boxError} role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
