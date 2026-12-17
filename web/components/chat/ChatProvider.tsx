"use client";

import { createContext, useContext, useMemo, useRef, useState, type ReactNode } from "react";

/** Sends a question; false when it was not sent (one is already on its way). */
export type Asker = (question: string) => boolean;

type Chat = {
  open: boolean;
  /** Opens the panel and sends the question. False when the panel couldn't take it yet. */
  ask: Asker;
  /** Closes the panel and puts the focus back in the Ask box. */
  close: () => void;
  /** Called by the Ask box: how to put the focus back in it. */
  setFocusAsk: (focus: (() => void) | null) => void;
  /** Called by the panel: how a question reaches it. */
  setAsker: (asker: Asker | null) => void;
};

const ChatContext = createContext<Chat | null>(null);

/** What the header's Ask box and the panel share: open or closed, the way a question gets to
 * the panel, and the Ask box to send the focus back to. The conversation itself lives in the
 * panel, which stays mounted, so closing it keeps the chat until the page is reloaded. */
export function ChatProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const focusAsk = useRef<(() => void) | null>(null);
  const asker = useRef<Asker | null>(null);
  const chat = useMemo<Chat>(
    () => ({
      open,
      ask: (question) => {
        if (asker.current === null) return false;
        const sent = asker.current(question);
        setOpen(true); // shows the answer on its way even when this one was not sent
        return sent;
      },
      close: () => {
        setOpen(false);
        focusAsk.current?.();
      },
      setFocusAsk: (focus) => {
        focusAsk.current = focus;
      },
      setAsker: (next) => {
        asker.current = next;
      },
    }),
    [open],
  );
  return <ChatContext.Provider value={chat}>{children}</ChatContext.Provider>;
}

export function useChat(): Chat {
  const chat = useContext(ChatContext);
  if (chat === null) throw new Error("useChat needs a ChatProvider around it");
  return chat;
}
