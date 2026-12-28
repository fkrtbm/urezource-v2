import React, { useState } from "react";
import { Alert, Linking, Platform, Text } from "react-native";
import { useRouter } from "expo-router";
import { useAuth } from "@/lib/auth";
import { Button, Card, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const STORE_SUBSCRIPTIONS = Platform.OS === "android"
  ? "https://play.google.com/store/account/subscriptions"
  : "https://apps.apple.com/account/subscriptions";

const Heading = ({ children }: { children: string }) => (
  <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 6 }}>{children}</Text>
);

export default function DeleteAccount() {
  const router = useRouter();
  const { user, deleteAccount } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const u = user as any;
  const storePro = u?.subscription_source === "iap"
    && ["active", "trialing"].includes(String(u?.subscription_status))
    && !u?.cancel_at_period_end;

  async function remove() {
    setError("");
    setBusy(true);
    try {
      await deleteAccount(password);
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  }

  function confirm() {
    if (Platform.OS === "web") {
      void remove();
      return;
    }
    Alert.alert("Delete your account?", "This can't be undone.", [
      { text: "Keep my account", style: "cancel" },
      { text: "Delete", style: "destructive", onPress: () => void remove() },
    ]);
  }

  return (
    <Screen scroll>
      <H1>Delete account</H1>
      <P muted>This permanently erases your uRezource account. It can't be undone.</P>

      <Card>
        <Heading>What happens</Heading>
        <P muted>• Your profile, listings, photos, favorites and sign-in details are erased.</P>
        <P muted>• Your name becomes "Deleted user" on past bookings, reviews and chats.</P>
        <P muted>• Booking requests that haven't been paid are cancelled.</P>
        <P muted>• Pro that you pay for on the website is cancelled.</P>
        <P muted>• Guides that other students bought stay available to them. Your other guides are removed.</P>
        <P muted>• We keep only the payment records the law requires.</P>
      </Card>

      <Card>
        <Heading>Before you delete</Heading>
        <P muted>• Paid bookings must be finished and paid out, or refunded.</P>
        <P muted>• Open disputes must be resolved.</P>
        <P muted>• Guide earnings must be paid out. If some are waiting, email support@urezource.ca.</P>
        {storePro && (
          <>
            <P muted>• Your Pro subscription is billed by {Platform.OS === "android" ? "Google Play" : "Apple"}, and only you can cancel it. Deleting your account does not stop the charges.</P>
            <Button title={Platform.OS === "android" ? "Open Google Play subscriptions" : "Open Apple subscriptions"} icon="open-outline" onPress={() => Linking.openURL(STORE_SUBSCRIPTIONS)} variant="ghost" />
          </>
        )}
        <P muted>If something is still open, we'll tell you what when you try to delete.</P>
      </Card>

      <Card>
        <Heading>Confirm it's you</Heading>
        <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry />
        <ErrorText>{error}</ErrorText>
        <Button title="Delete my account permanently" onPress={confirm} loading={busy} disabled={!password} variant="danger" />
        <Button title="Keep my account" onPress={() => router.back()} variant="ghost" />
      </Card>
    </Screen>
  );
}
