import React, { useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { api } from "@/lib/api";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

const CATEGORIES: [string, string][] = [
  ["booking", "Booking problem"],
  ["payment", "Payment"],
  ["account", "Account"],
  ["bug", "App problem"],
  ["other", "Something else"],
];

export default function NewSupportRequest() {
  const router = useRouter();
  const { booking_id } = useLocalSearchParams<{ booking_id?: string }>();
  const [category, setCategory] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      const t = await api<{ id: string }>("/support/tickets", {
        body: { category, subject: subject.trim(), message: message.trim(), booking_id: booking_id || undefined },
      });
      router.replace(`/support/${t.id}` as any);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>New request</H1>
      <P muted>What's it about?</P>
      {CATEGORIES.map(([value, label]) => (
        <Button key={value} title={label} onPress={() => setCategory(value)} variant={category === value ? "primary" : "ghost"} />
      ))}
      {booking_id ? <P muted>This request will be linked to your booking.</P> : null}
      <Field label="Subject" value={subject} onChangeText={setSubject} maxLength={100} />
      <Field label="Tell us what happened" value={message} onChangeText={setMessage} multiline maxLength={2000} style={{ minHeight: 140, textAlignVertical: "top" }} />
      <P muted>Never include your password or card number.</P>
      <ErrorText>{error}</ErrorText>
      <Button title="Send request" onPress={submit} loading={busy} disabled={!category || subject.trim().length < 3 || !message.trim()} />
    </Screen>
  );
}
