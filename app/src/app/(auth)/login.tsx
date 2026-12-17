import React, { useState } from "react";
import { Link } from "expo-router";
import { View } from "react-native";
import { useAuth } from "@/lib/auth";
import { Brand, Button, ErrorText, Field, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function Login() {
  const { signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      await signIn(email.trim(), password);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <Brand />
      <P muted>Services, rentals and guides from students on your campus.</P>
      <View style={{ height: 12 }} />
      <Field label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
      <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" onSubmitEditing={submit} />
      <ErrorText>{error}</ErrorText>
      <Button title="Log in" onPress={submit} loading={busy} disabled={!email || !password} />
      <Link href="/forgot-password" style={{ color: colors.accent, marginTop: 12, textAlign: "center" }}>Forgot your password?</Link>
      <Link href="/signup" style={{ color: colors.text, marginTop: 20, textAlign: "center" }}>New here? Create an account</Link>
    </Screen>
  );
}
