import React, { useCallback, useEffect, useState } from "react";
import { useRouter } from "expo-router";
import { AppState, Linking, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { LEGAL } from "@/lib/config";
import { Badge, Button, Card, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { Stars } from "@/components/Stars";
import { colors, tint } from "@/theme";

type Payouts = { connected: boolean; payouts_enabled: boolean; requirements_due: string[] };

function friendly(message: string): string {
  return /not available yet/i.test(message) ? "Payouts aren't open yet. We'll let you know when they are." : message;
}

export default function Profile() {
  const router = useRouter();
  const { user, signOut, deleteAccount } = useAuth();
  const [payouts, setPayouts] = useState<Payouts | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [password, setPassword] = useState("");

  const loadPayouts = useCallback(() => {
    api<Payouts>("/payouts/status").then(setPayouts).catch(() => {});
  }, []);

  useEffect(() => {
    loadPayouts();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") loadPayouts(); });
    return () => sub.remove();
  }, [loadPayouts]);

  async function openStripe(path: string, method?: "POST") {
    setError("");
    setBusy(true);
    try {
      const { url } = await api<{ url: string }>(path, method ? { method, body: {} } : undefined);
      await Linking.openURL(url);
    } catch (e: any) {
      setError(friendly(e.message));
    } finally {
      setBusy(false);
    }
  }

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

  if (!user) return null;
  const isPro = user.subscription_tier === "pro" && (user.subscription_status === "active" || user.subscription_status === "trialing");
  return (
    <Screen scroll>
      <H1>{user.display_name}</H1>
      <View style={{ flexDirection: "row", marginBottom: 8 }}>
        {user.verified_school && <Badge label="Verified student" />}
        {isPro && <Badge label="Pro" />}
      </View>
      <P muted>{user.email}</P>
      {user.institution_name ? <P muted>{user.institution_name}</P> : null}
      <Stars avg={user.rating_avg} count={user.rating_count} />
      <Button title="View my public profile" icon="person-circle-outline" iconColor={tint.profile} onPress={() => router.push({ pathname: "/user/[id]", params: { id: user.id } })} variant="ghost" />
      <Button title="Edit profile" icon="create-outline" iconColor={tint.bookings} onPress={() => router.push("/edit-profile")} variant="ghost" />
      <Button title="Security (2-step sign-in)" icon="shield-checkmark-outline" iconColor={tint.browse} onPress={() => router.push("/security" as any)} variant="ghost" />
      <Button title="Favorites" icon="heart-outline" iconColor={tint.inbox} onPress={() => router.push("/favorites")} variant="ghost" />

      <Card>
        <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>Sell on uRezource</Text>
        <Button title="Create a listing" icon="add-circle" onPress={() => router.push("/listing/new")} />
        <Button title="My listings" icon="pricetags-outline" iconColor={tint.browse} onPress={() => router.push("/my-listings")} variant="ghost" />
        <Button title="Write a guide" icon="pencil-outline" iconColor={tint.guides} onPress={() => router.push("/guide/new")} variant="ghost" />
        <Button title="My guides" icon="library-outline" iconColor={tint.guides} onPress={() => router.push("/my-guides")} variant="ghost" />
        <Button title="Guide earnings" icon="cash-outline" iconColor={tint.bookings} onPress={() => router.push("/earnings")} variant="ghost" />
      </Card>

      <Card>
        <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>uRezource Pro</Text>
        <P muted>{isPro ? "You're a Pro member." : "A lower seller fee and the Pro guide library."}</P>
        <Button title={isPro ? "Manage Pro" : "See Pro"} icon="star" iconColor={isPro ? tint.bookings : undefined} onPress={() => router.push("/pro")} variant={isPro ? "ghost" : "primary"} />
      </Card>

      <Card>
        <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>Get paid</Text>
        {payouts?.payouts_enabled ? (
          <>
            <P muted>Payouts are on. Your earnings go to your bank through Stripe.</P>
            <Button title="Open Stripe dashboard" icon="card-outline" iconColor={tint.guides} onPress={() => openStripe("/payouts/dashboard-link")} loading={busy} variant="ghost" />
          </>
        ) : payouts?.connected ? (
          <>
            <P muted>Almost there. Stripe still needs a few details before you can be paid.</P>
            <Button title="Finish payout setup" icon="card" onPress={() => openStripe("/payouts/onboard", "POST")} loading={busy} />
          </>
        ) : (
          <>
            <P muted>Add your bank details through Stripe to get paid for services and rentals.</P>
            <Button title="Set up payouts" icon="card" onPress={() => openStripe("/payouts/onboard", "POST")} loading={busy} />
          </>
        )}
      </Card>

      {user.role === "admin" && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>Admin</Text>
          <Button title="Admin tools" icon="construct-outline" iconColor={tint.bookings} onPress={() => router.push("/admin")} variant="ghost" />
        </Card>
      )}

      <ErrorText>{error}</ErrorText>
      <Button title="Blocked users" icon="ban-outline" iconColor={tint.danger} onPress={() => router.push("/blocked-users")} variant="ghost" />
      <Button title="Terms" icon="document-text-outline" iconColor={tint.guides} onPress={() => Linking.openURL(LEGAL.terms)} variant="ghost" />
      <Button title="Privacy policy" icon="lock-closed-outline" iconColor={tint.guides} onPress={() => Linking.openURL(LEGAL.privacy)} variant="ghost" />
      <Button title="Contact support" icon="mail-outline" iconColor={tint.inbox} onPress={() => Linking.openURL(LEGAL.support)} variant="ghost" />
      <Button title="Log out" icon="log-out-outline" onPress={signOut} variant="ghost" />

      <View style={{ marginTop: 28 }}>
        {confirmDelete ? (
          <Card>
            <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 6 }}>Delete your account?</Text>
            <P muted>This removes your profile and listings. Bookings in progress should be finished or cancelled first. It can't be undone.</P>
            <Field label="Enter your password to confirm" value={password} onChangeText={setPassword} secureTextEntry />
            <Button title="Delete my account" onPress={remove} loading={busy} disabled={!password} variant="danger" />
            <Button title="Keep my account" onPress={() => { setConfirmDelete(false); setPassword(""); }} variant="ghost" />
          </Card>
        ) : (
          <Button title="Delete account" onPress={() => setConfirmDelete(true)} variant="ghost" />
        )}
      </View>
    </Screen>
  );
}
