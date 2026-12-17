import React, { useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Brand, Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

export default function ResetPassword() {
  const { token } = useLocalSearchParams<{ token?: string }>();
  const router = useRouter();
  const { applyAuth } = useAuth();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const valid = password.length >= 8 && password === confirm;

  async function submit() {
    setError("");
    setBusy(true);
    try {
      const r = await api<{ access_token: string; user: any }>("/auth/reset-password", { body: { token, new_password: password } });
      await applyAuth(r);
      router.replace("/");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <Brand />
      <H1>Choose a new password</H1>
      {!token && <P muted>This reset link is missing its code. Open the link from your email again.</P>}
      <Field label="New password (at least 8 characters)" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" />
      <Field label="Confirm new password" value={confirm} onChangeText={setConfirm} secureTextEntry autoCapitalize="none" error={confirm && password !== confirm ? "Passwords don't match" : undefined} />
      <ErrorText>{error}</ErrorText>
      <Button title="Save password" onPress={submit} loading={busy} disabled={!valid || !token} />
    </Screen>
  );
}
