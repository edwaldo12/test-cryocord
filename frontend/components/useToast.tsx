"use client";

import { useCallback, useRef, useState } from "react";

export function useToast() {
  const [msg, setMsg] = useState<{ text: string; error?: boolean } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>();

  const show = useCallback((text: string, error = false) => {
    setMsg({ text, error });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setMsg(null), 3800);
  }, []);

  const node = msg ? <div className={`toast${msg.error ? " error" : ""}`}>{msg.text}</div> : null;
  return { show, node };
}
