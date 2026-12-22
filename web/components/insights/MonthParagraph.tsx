"use client";

import { useEffect, useState } from "react";
import { apiRead } from "@/lib/client";
import type { MonthlySummaryReply } from "@/lib/types";
import styles from "./insights.module.css";

export function MonthParagraph({ month }: { month: string }) {
  const [text, setText] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    apiRead<MonthlySummaryReply>(`/insights/summary/${month}?paragraph=true`).then((reply) => {
      if (!current || !reply.ok) return;
      const { paragraph } = reply.data;
      if (paragraph.status === "checked" && paragraph.text !== null) setText(paragraph.text);
    });
    return () => {
      current = false;
    };
  }, [month]);

  return text === null ? null : <p className={styles.paragraph}>{text}</p>;
}
