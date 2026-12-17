import React, { useState } from "react";
import { Link, useLocalSearchParams } from "expo-router";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

// Opened from the link in the reset email: /reset-password?token=...
export default function ResetPassword() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  const { applyAuth } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      await applyAuth(await api("/auth/reset-password", { body: { token, new_password: password } }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Choose a new password</H1>
      {token ? (
        <>
          <Field label="New password (8+ characters)" value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
          <ErrorText>{error}</ErrorText>
          <Button title="Save and log in" onPress={submit} loading={busy} disabled={password.length < 8} />
        </>
      ) : (
        <P>This link is missing its token. Request a new reset email.</P>
      )}
      <Link href="/forgot-password" style={{ color: colors.accent, marginTop: 16, textAlign: "center" }}>Request a new link</Link>
    </Screen>
  );
}
