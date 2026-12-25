import React, { useCallback, useEffect, useState } from "react";
import { Linking, Text, View } from "react-native";
import { api } from "@/lib/api";
import { Button, Card, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Status = { enabled: boolean; methods: string[]; recovery_remaining: number };
type TotpSetup = { secret: string; otpauth_url: string };
type Confirmed = { recovery_codes: string[] };

export default function Security() {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<"" | "totp" | "email">("");
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [action, setAction] = useState<"" | "disable" | "regen">("");
  const [password, setPassword] = useState("");

  const load = useCallback(async () => {
    try {
      setStatus(await api<Status>("/auth/2fa/status"));
    } catch (e: any) {
      setError(e.message);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function run(fn: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const startTotp = () => run(async () => {
    setSetup(await api<TotpSetup>("/auth/2fa/totp/setup", { body: {} }));
    setMode("totp");
    setCode("");
  });

  const startEmail = () => run(async () => {
    await api("/auth/2fa/email/enable", { body: {} });
    setMode("email");
    setCode("");
  });

  const confirm = () => run(async () => {
    const path = mode === "totp" ? "/auth/2fa/totp/confirm" : "/auth/2fa/email/confirm";
    const r = await api<Confirmed>(path, { body: { code: code.trim() } });
    if (r.recovery_codes.length) setCodes(r.recovery_codes);
    setMode("");
    setSetup(null);
    setCode("");
    await load();
  });

  const submitAction = () => run(async () => {
    if (action === "disable") {
      await api("/auth/2fa/disable", { body: { password } });
      setCodes([]);
    } else {
      const r = await api<Confirmed>("/auth/2fa/recovery/regenerate", { body: { password } });
      setCodes(r.recovery_codes);
    }
    setAction("");
    setPassword("");
    await load();
  });

  const has = (m: string) => !!status?.methods.includes(m);

  return (
    <Screen scroll>
      <H1>Two-step sign-in</H1>
      <P muted>Add a second step when you log in, so a stolen password isn't enough to get into your account.</P>

      {codes.length > 0 && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 6 }}>Save your recovery codes</Text>
          <P muted>Write these down or store them somewhere safe. Each works once if you lose access to your phone or email. They won't be shown again.</P>
          {codes.map((c) => <Text key={c} selectable style={{ color: colors.text, fontSize: 18, letterSpacing: 1, marginVertical: 2 }}>{c}</Text>)}
          <Button title="I've saved them" onPress={() => setCodes([])} variant="ghost" />
        </Card>
      )}

      <Card>
        <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 4 }}>
          {status?.enabled ? "Two-step sign-in is on" : "Two-step sign-in is off"}
        </Text>
        {status?.enabled && <P muted>Recovery codes left: {status.recovery_remaining}</P>}
      </Card>

      {mode === "" && (
        <>
          <Card>
            <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 4 }}>Authenticator app</Text>
            <P muted>Use Google Authenticator, 1Password or a similar app. Works without a signal.</P>
            {has("totp") ? <P muted>On</P> : <Button title="Set up authenticator app" onPress={startTotp} loading={busy} />}
          </Card>
          <Card>
            <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 4 }}>Email code</Text>
            <P muted>We email you a 6-digit code each time you log in.</P>
            {has("email") ? <P muted>On</P> : <Button title="Turn on email codes" onPress={startEmail} loading={busy} />}
          </Card>
        </>
      )}

      {mode === "totp" && setup && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 6 }}>Set up your authenticator app</Text>
          <P muted>1. Open your authenticator app and add an account. Tap the button below to open it, or type this key in yourself.</P>
          <Text selectable style={{ color: colors.accent, fontSize: 16, letterSpacing: 1, marginBottom: 10 }}>{setup.secret}</Text>
          <Button title="Open in authenticator app" onPress={() => Linking.openURL(setup.otpauth_url).catch(() => setError("No authenticator app found. Type the key in manually."))} variant="ghost" />
          <P muted>2. Enter the 6-digit code it shows.</P>
          <Field label="6-digit code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6} />
          <Button title="Turn on" onPress={confirm} loading={busy} disabled={code.trim().length !== 6} />
          <Button title="Cancel" onPress={() => { setMode(""); setSetup(null); }} variant="ghost" />
        </Card>
      )}

      {mode === "email" && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 6 }}>Check your email</Text>
          <P muted>We sent a 6-digit code to your account email. Enter it to turn on email codes.</P>
          <Field label="6-digit code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6} />
          <Button title="Turn on" onPress={confirm} loading={busy} disabled={code.trim().length !== 6} />
          <Button title="Cancel" onPress={() => setMode("")} variant="ghost" />
        </Card>
      )}

      {status?.enabled && mode === "" && (
        <View style={{ marginTop: 8 }}>
          {action === "" ? (
            <>
              <Button title="Get new recovery codes" onPress={() => setAction("regen")} variant="ghost" />
              <Button title="Turn off two-step sign-in" onPress={() => setAction("disable")} variant="ghost" />
            </>
          ) : (
            <Card>
              <P muted>{action === "disable" ? "Enter your password to turn off two-step sign-in." : "Enter your password to get new recovery codes. Old ones stop working."}</P>
              <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry />
              <Button title={action === "disable" ? "Turn off" : "Get new codes"} onPress={submitAction} loading={busy} disabled={!password} variant={action === "disable" ? "danger" : "primary"} />
              <Button title="Cancel" onPress={() => { setAction(""); setPassword(""); }} variant="ghost" />
            </Card>
          )}
        </View>
      )}

      <ErrorText>{error}</ErrorText>
    </Screen>
  );
}
