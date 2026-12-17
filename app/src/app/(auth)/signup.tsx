import React, { useState } from "react";
import { Link } from "expo-router";
import { Linking, Pressable, Switch, Text, View } from "react-native";
import { useAuth } from "@/lib/auth";
import { Brand, Button, ErrorText, Field, P, Screen } from "@/components/ui";
import { LEGAL } from "@/lib/config";
import { colors } from "@/theme";

export default function Signup() {
  const { signUp } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [adult, setAdult] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      await signUp({ email: email.trim(), password, display_name: name.trim() });
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <Brand />
      <P muted>Use your school email. We'll send a code to confirm you're a student.</P>
      <View style={{ height: 8 }} />
      <Field label="Display name" value={name} onChangeText={setName} maxLength={80} />
      <Field label="School email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" placeholder="you@mail.utoronto.ca" />
      <Field label="Password (8+ characters)" value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
      <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 6 }}>
        <Switch value={adult} onValueChange={setAdult} trackColor={{ true: colors.accent }} />
        <Text style={{ color: colors.text, flex: 1, marginLeft: 10, fontSize: 13 }}>
          I'm 18 or older and agree to the{" "}
          <Text style={{ color: colors.accent }} onPress={() => Linking.openURL(LEGAL.terms)}>Terms</Text> and{" "}
          <Text style={{ color: colors.accent }} onPress={() => Linking.openURL(LEGAL.privacy)}>Privacy Policy</Text>.
        </Text>
      </View>
      <ErrorText>{error}</ErrorText>
      <Button title="Create account" onPress={submit} loading={busy} disabled={!adult || !name.trim() || !email || password.length < 8} />
      <Pressable><Link href="/login" style={{ color: colors.text, marginTop: 16, textAlign: "center" }}>I already have an account</Link></Pressable>
    </Screen>
  );
}
