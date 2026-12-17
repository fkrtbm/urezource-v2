import React, { useState } from "react";
import { View } from "react-native";
import { api } from "@/lib/api";
import { Button, Card, Chip, ErrorText, Field, P } from "@/components/ui";

const REASONS: [string, string][] = [
  ["spam", "Spam"],
  ["scam", "Scam or fraud"],
  ["offensive", "Offensive"],
  ["unsafe", "Unsafe"],
  ["off_platform_payment", "Asks to pay outside uRezource"],
  ["other", "Something else"],
];

type Props = { targetType: "listing" | "guide" | "user" | "booking"; targetId: string; subjectUserId: string };

/** Report this content, or block the person behind it. */
export function ReportBlock({ targetType, targetId, subjectUserId }: Props) {
  const [mode, setMode] = useState<"" | "report" | "block">("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<unknown>, done: string) {
    setError("");
    setBusy(true);
    try {
      await fn();
      setMsg(done);
      setMode("");
      setReason("");
      setNote("");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={{ marginTop: 24 }}>
      {msg ? <P muted>{msg}</P> : null}
      {mode === "" && (
        <>
          <Button title="Report" onPress={() => { setMsg(""); setMode("report"); }} variant="ghost" />
          <Button title="Block this user" onPress={() => { setMsg(""); setMode("block"); }} variant="ghost" />
        </>
      )}
      {mode === "report" && (
        <Card>
          <P>What's wrong?</P>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
            {REASONS.map(([v, l]) => <Chip key={v} label={l} active={reason === v} onPress={() => setReason(v)} />)}
          </View>
          <Field label="Details (optional)" value={note} onChangeText={setNote} multiline maxLength={1000} />
          <ErrorText>{error}</ErrorText>
          <Button
            title="Send report"
            onPress={() => run(() => api("/reports", { body: { target_type: targetType, target_id: targetId, reason, note: note.trim() || undefined } }), "Thanks. Our team will review this report.")}
            loading={busy}
            disabled={!reason}
          />
          <Button title="Cancel" onPress={() => setMode("")} variant="ghost" />
        </Card>
      )}
      {mode === "block" && (
        <Card>
          <P>You won't see this person's listings or guides, and they won't be able to book you. You can undo this from your profile.</P>
          <ErrorText>{error}</ErrorText>
          <Button
            title="Block"
            onPress={() => run(() => api("/blocks", { body: { user_id: subjectUserId } }), "User blocked.")}
            loading={busy}
            variant="danger"
          />
          <Button title="Cancel" onPress={() => setMode("")} variant="ghost" />
        </Card>
      )}
    </View>
  );
}
