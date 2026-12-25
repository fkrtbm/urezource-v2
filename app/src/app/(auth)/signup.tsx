import React, { useEffect, useState } from "react";
import { Link } from "expo-router";
import { Linking, Pressable, Switch, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { User } from "@/lib/types";
import { Brand, Button, Card, ErrorText, Field, P, Screen } from "@/components/ui";
import { LEGAL } from "@/lib/config";
import { colors } from "@/theme";

type School = { id: string; name: string; province?: string };
type AuthResponse = { access_token: string; user: User };

export default function Signup() {
  const { applyAuth } = useAuth();
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<School[]>([]);
  const [school, setSchool] = useState<School | null>(null);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [adult, setAdult] = useState(false);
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

  const phoneDigits = phone.replace(/\D/g, "");
  const mismatch = confirm.length > 0 && confirm !== password;
  const valid = !!first.trim() && !!last.trim() && !!school && !!email.trim() && phoneDigits.length >= 10
    && password.length >= 8 && confirm === password && adult;

  async function submit() {
    if (!school) return;
    setError("");
    setBusy(true);
    try {
      const r = await api<AuthResponse>("/auth/signup-v2", {
        body: {
          first_name: first.trim(), last_name: last.trim(), email: email.trim(), phone: phone.trim(),
          institution_id: school.id, password, age_confirmed: true,
        },
      });
      await applyAuth(r);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <Brand />
      <P muted>Sign up with your school email. We'll send a code to confirm you're a student.</P>
      <View style={{ height: 8 }} />
      <Field label="First name" value={first} onChangeText={setFirst} maxLength={40} autoComplete="given-name" />
      <Field label="Last name" value={last} onChangeText={setLast} maxLength={40} autoComplete="family-name" />

      {school ? (
        <Card>
          <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 4 }}>School</Text>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16 }}>{school.name}</Text>
          <Button title="Change school" onPress={() => { setSchool(null); setQuery(""); }} variant="ghost" />
        </Card>
      ) : (
        <>
          <Field label="School" value={query} onChangeText={setQuery} placeholder="Start typing your school's name" autoCorrect={false} />
          {results.map((s) => (
            <Pressable key={s.id} onPress={() => { setSchool(s); setResults([]); }} style={{ paddingVertical: 10, paddingHorizontal: 4, borderBottomWidth: 1, borderBottomColor: colors.border }}>
              <Text style={{ color: colors.text }}>{s.name}{s.province ? `  (${s.province})` : ""}</Text>
            </Pressable>
          ))}
          <View style={{ height: 12 }} />
        </>
      )}

      <Field label="School email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" placeholder="name@yourschool.ca" />
      <Field label="Phone number" value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" placeholder="(416) 555-0123" />
      <Field label="Password (8+ characters)" value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
      <Field label="Confirm password" value={confirm} onChangeText={setConfirm} secureTextEntry autoComplete="new-password" error={mismatch ? "Passwords don't match" : undefined} />
      <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 6 }}>
        <Switch value={adult} onValueChange={setAdult} trackColor={{ true: colors.accent }} />
        <Text style={{ color: colors.text, flex: 1, marginLeft: 10, fontSize: 13 }}>
          I'm 18 or older and agree to the{" "}
          <Text style={{ color: colors.accent }} onPress={() => Linking.openURL(LEGAL.terms)}>Terms</Text> and{" "}
          <Text style={{ color: colors.accent }} onPress={() => Linking.openURL(LEGAL.privacy)}>Privacy Policy</Text>.
        </Text>
      </View>
      <ErrorText>{error}</ErrorText>
      <Button title="Create account" onPress={submit} loading={busy} disabled={!valid} />
      <Pressable><Link href="/login" style={{ color: colors.text, marginTop: 16, textAlign: "center" }}>I already have an account</Link></Pressable>
    </Screen>
  );
}
