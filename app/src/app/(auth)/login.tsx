import React, { useState } from "react";
import { Link } from "expo-router";
import { View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Brand, Button, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const LABELS: Record<string, string> = { totp: "Authenticator app", email: "Email code", recovery: "Recovery code" };

function SecondStep() {
  const { pendingMfa, completeMfa, cancelMfa } = useAuth();
  const methods = pendingMfa?.methods ?? [];
  const [method, setMethod] = useState(methods[0] ?? "recovery");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function sendEmail() {
    if (!pendingMfa) return;
    setError("");
    setNote("");
    setBusy(true);
    try {
      await api("/auth/2fa/send", { body: { challenge_id: pendingMfa.challengeId } });
      setNote("We emailed you a code. It expires in 10 minutes.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    setError("");
    setBusy(true);
    try {
      await completeMfa(method, code.trim());
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <Brand />
      <H1>Two-step sign-in</H1>
      <P muted>Enter a code to finish logging in.</P>
      <View style={{ flexDirection: "row", flexWrap: "wrap", marginVertical: 8 }}>
        {methods.map((m) => (
          <Chip key={m} label={LABELS[m] ?? m} active={method === m} onPress={() => { setMethod(m); setCode(""); setError(""); setNote(""); }} />
        ))}
      </View>
      {method === "email" && <Button title="Email me a code" onPress={sendEmail} loading={busy} variant="ghost" />}
      {method === "recovery" && <P muted>Use one of the recovery codes you saved. Each works once.</P>}
      {note ? <P muted>{note}</P> : null}
      <Field
        label={method === "recovery" ? "Recovery code" : "6-digit code"}
        value={code}
        onChangeText={setCode}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType={method === "recovery" ? "default" : "number-pad"}
        textContentType="oneTimeCode"
        maxLength={20}
        onSubmitEditing={submit}
      />
      <ErrorText>{error}</ErrorText>
      <Button title="Confirm" onPress={submit} loading={busy} disabled={code.trim().length < 4} />
      <Button title="Back to log in" onPress={cancelMfa} variant="ghost" />
    </Screen>
  );
}

export default function Login() {
  const { signIn, pendingMfa } = useAuth();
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

  if (pendingMfa) return <SecondStep />;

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
