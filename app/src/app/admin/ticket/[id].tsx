import React, { useCallback, useState } from "react";
import { useFocusEffect, useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator } from "react-native";
import { api } from "@/lib/api";
import { Badge, Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { Thread, type SupportMessage } from "@/components/SupportThread";
import { colors } from "@/theme";

type Status = "open" | "answered" | "resolved";
type Ticket = {
  id: string;
  subject: string;
  category: string;
  status: Status;
  booking_id?: string | null;
  messages: SupportMessage[];
  user: { id?: string; display_name: string; email?: string; institution_name?: string | null };
};

export default function AdminTicket() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [t, setT] = useState<Ticket | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => {
    api<Ticket>(`/admin/support/${id}`).then(setT).catch((e) => setError(e.message));
  }, [id]);
  useFocusEffect(load);

  async function send(resolve: boolean) {
    setError("");
    setBusy(resolve ? "resolve" : "send");
    try {
      setT(await api<Ticket>(`/admin/support/${id}/reply`, { body: { message: text.trim(), resolve } }));
      setText("");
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
      <Badge label={t.status} />
      <P muted>{t.user.display_name}{t.user.email ? `  ${t.user.email}` : ""}{t.user.institution_name ? `  ${t.user.institution_name}` : ""}</P>
      {t.booking_id ? <Button title="View booking" onPress={() => router.push({ pathname: "/booking/[id]", params: { id: t.booking_id! } })} variant="ghost" /> : null}
      <Thread messages={t.messages} viewer="staff" userName={t.user.display_name} />
      <Field label="Reply" value={text} onChangeText={setText} multiline maxLength={2000} style={{ minHeight: 120, textAlignVertical: "top" }} />
      <ErrorText>{error}</ErrorText>
      <Button title="Send reply" onPress={() => send(false)} loading={busy === "send"} disabled={!text.trim()} />
      <Button title="Send and resolve" onPress={() => send(true)} loading={busy === "resolve"} disabled={!text.trim()} variant="ghost" />
    </Screen>
  );
}
