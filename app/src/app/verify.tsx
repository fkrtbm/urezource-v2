import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { Button, ErrorText, Field, H1, P, Screen } from "@/components/ui";

type Status = { school_email: string; code_sent: boolean; resend_in: number };

export default function Verify() {
  const { setUser, signOut } = useAuth();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Status>("/auth/verify/status")
      .then(async (s) => {
        setEmail(s.school_email);
        setSent(s.code_sent);
        if (!s.code_sent && s.school_email) {
          try {
            await api("/auth/verify/start", { body: { school_email: s.school_email } });
            setSent(true);
          } catch {
            // The button below still lets the user pick another email or try again.
          }
        }
      })
      .catch(() => {});
  }, []);

  async function send() {
    setError("");
    setBusy(true);
    try {
      await api("/auth/verify/start", { body: { school_email: email.trim() } });
      setSent(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function check() {
    setError("");
    setBusy(true);
    try {
      setUser(await api<User>("/auth/verify/check", { body: { code } }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Verify your school email</H1>
      <P muted>{sent ? "We emailed a 6-digit code to your school address. It expires in 15 minutes." : "We'll email a 6-digit code to your school address. It expires in 15 minutes."}</P>
      <Field label="School email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
      <Button title={sent ? "Send a new code" : "Send code"} onPress={send} loading={busy && !code} disabled={!email} variant={sent ? "ghost" : "primary"} />
      {sent && (
        <>
          <Field label="6-digit code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6} />
          <Button title="Confirm" onPress={check} loading={busy && !!code} disabled={code.length !== 6} />
        </>
      )}
      <ErrorText>{error}</ErrorText>
      <Button title="Log out" onPress={signOut} variant="ghost" />
    </Screen>
  );
}
