import React, { useState } from "react";
import { Link } from "expo-router";
import { api } from "@/lib/api";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      await api("/auth/forgot-password", { body: { email: email.trim() } });
      setSent(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Reset your password</H1>
      {sent ? (
        <P>If that email has an account, a reset link is on its way. The link opens uRezource in your browser.</P>
      ) : (
        <>
          <P muted>We'll email you a link to choose a new password.</P>
          <Field label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
          <ErrorText>{error}</ErrorText>
          <Button title="Send reset link" onPress={submit} loading={busy} disabled={!email} />
        </>
      )}
      <Link href="/login" style={{ color: colors.accent, marginTop: 16, textAlign: "center" }}>Back to log in</Link>
    </Screen>
  );
}
