import React, { useCallback, useState } from "react";
import { useFocusEffect, useLocalSearchParams } from "expo-router";
import { ActivityIndicator } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { Thread, type SupportMessage } from "@/components/SupportThread";
import { colors } from "@/theme";

type Status = "open" | "answered" | "resolved";
type Ticket = { id: string; subject: string; status: Status; messages: SupportMessage[] };

const STATUS: Record<Status, string> = { open: "Waiting for us", answered: "Answered", resolved: "Resolved" };

export default function SupportTicket() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [t, setT] = useState<Ticket | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api<Ticket>(`/support/tickets/${id}`).then(setT).catch((e) => setError(e.message));
  }, [id]);
  useFocusEffect(load);

  async function send() {
    setError("");
    setBusy("send");
    try {
      setT(await api<Ticket>(`/support/tickets/${id}/reply`, { body: { message: text.trim() } }));
      setText("");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function close() {
    setError("");
    setBusy("close");
    try {
      setT(await api<Ticket>(`/support/tickets/${id}/close`, { method: "POST", body: {} }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  if (!t) return error ? <Screen><ErrorText>{error}</ErrorText></Screen> : <Screen><ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} /></Screen>;
  return (
    <Screen scroll>
      <H1>{t.subject}</H1>
      <Badge label={STATUS[t.status]} />
      <Thread messages={t.messages} viewer="user" userName="You" />
      {t.status === "resolved" ? <P muted>This request is resolved. Replying will reopen it.</P> : null}
      <Field label="Your reply" value={text} onChangeText={setText} multiline maxLength={2000} style={{ minHeight: 100, textAlignVertical: "top" }} />
      <ErrorText>{error}</ErrorText>
      <Button title="Send reply" onPress={send} loading={busy === "send"} disabled={!text.trim()} />
      {t.status !== "resolved" ? <Button title="Mark as resolved" onPress={close} loading={busy === "close"} variant="ghost" /> : null}
    </Screen>
  );
}
