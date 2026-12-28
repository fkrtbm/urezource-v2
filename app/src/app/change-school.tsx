import React, { useEffect, useState } from "react";
import { Pressable, Text } from "react-native";
import { useRouter } from "expo-router";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { Button, Card, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type School = { id: string; name: string; province?: string };

export default function ChangeSchool() {
  const router = useRouter();
  const { user, setUser } = useAuth();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<School[]>([]);
  const [school, setSchool] = useState<School | null>(null);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (school || query.trim().length < 2) {
      setResults([]);
      return;
    }
    const t = setTimeout(() => {
      api<School[]>("/institutions", { query: { q: query.trim(), limit: 8 } }).then(setResults).catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(t);
  }, [query, school]);

  async function send() {
    setError("");
    setBusy(true);
    try {
      await api("/auth/verify/change/start", { body: { school_email: email.trim() } });
      setSent(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!school) return;
    setError("");
    setBusy(true);
    try {
      setUser(await api<User>("/auth/verify/change/check", { body: { code, institution_id: school.id } }));
      setDone(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Screen scroll>
        <H1>School changed</H1>
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>{user?.institution_name}</Text>
          <P muted>Your profile and listings now show this school. You can change school again in 30 days.</P>
        </Card>
        <Button title="Done" onPress={() => router.back()} />
      </Screen>
    );
  }

  return (
    <Screen scroll>
      <H1>Change school</H1>
      <P muted>Your listings move with you. We'll email a code to an address at your new school to confirm it. You can change school once every 30 days.</P>
      {user?.institution_name ? <P muted>Current school: {user.institution_name}</P> : null}

      {school ? (
        <Card>
          <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 4 }}>New school</Text>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16 }}>{school.name}</Text>
          <Button title="Pick a different school" onPress={() => { setSchool(null); setQuery(""); setSent(false); setCode(""); }} variant="ghost" />
        </Card>
      ) : (
        <>
          <Field label="New school" value={query} onChangeText={setQuery} placeholder="Start typing your school's name" autoCorrect={false} />
          {results.map((s) => (
            <Pressable key={s.id} onPress={() => { setSchool(s); setResults([]); }} style={{ paddingVertical: 10, paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: colors.border }}>
              <Text style={{ color: colors.text }}>{s.name}{s.province ? `  (${s.province})` : ""}</Text>
            </Pressable>
          ))}
        </>
      )}

      {school && (
        <>
          <Field label="Email at your new school" value={email} onChangeText={(v) => { setEmail(v); setSent(false); setCode(""); }} autoCapitalize="none" keyboardType="email-address" placeholder="name@newschool.ca" />
          <Button title={sent ? "Send a new code" : "Send code"} onPress={send} loading={busy && !code} disabled={!email.trim()} variant={sent ? "ghost" : "primary"} />
          {sent && (
            <>
              <P muted>We emailed a 6-digit code. It expires in 15 minutes.</P>
              <Field label="6-digit code" value={code} onChangeText={setCode} keyboardType="number-pad" maxLength={6} />
              <Button title="Confirm and switch school" onPress={confirm} loading={busy && !!code} disabled={code.length !== 6} />
            </>
          )}
        </>
      )}
      <ErrorText>{error}</ErrorText>
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
