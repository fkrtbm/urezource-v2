import React, { useEffect, useState } from "react";
import { useLocalSearchParams } from "expo-router";
import { Linking, Platform, Text } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { LEGAL } from "@/lib/config";
import { PRO_PRODUCT_ID } from "@/lib/guides";
import { buyProduct, productPrice, purchasesSupported, restorePurchases } from "@/lib/purchases";
import { Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const MANAGE_URL = Platform.OS === "ios" ? "https://apps.apple.com/account/subscriptions" : "https://play.google.com/store/account/subscriptions";

export default function Pro() {
  const { subscribed } = useLocalSearchParams<{ subscribed?: string }>();
  const { user, refreshUser } = useAuth();
  const [price, setPrice] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const web = Platform.OS === "web";

  const active = user?.subscription_tier === "pro" && (user.subscription_status === "active" || user.subscription_status === "trialing");
  const viaWebsite = user?.subscription_source === "stripe";

  useEffect(() => {
    productPrice(PRO_PRODUCT_ID, "pro").then(setPrice).catch(() => {});
  }, []);

  // Our server learns about the purchase through a webhook, so check a few times.
  async function waitForPro() {
    for (let i = 0; i < 10; i++) {
      const u = await refreshUser();
      if (u.subscription_tier === "pro") return true;
      await new Promise((r) => setTimeout(r, 1500));
    }
    return false;
  }

  useEffect(() => {
    if (subscribed === "1") waitForPro().then((ok) => { if (!ok) setNote("Your subscription is processing. Pro will turn on in a minute or two."); }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [subscribed]);

  async function openUrl(path: string) {
    const r = await api<{ url: string }>(path, { method: "POST", body: {} });
    (globalThis as any).location.href = r.url;
  }

  async function subscribe() {
    setError("");
    setNote("");
    setBusy(true);
    try {
      if (web) {
        await openUrl("/pro/checkout");
        return;
      }
      if (!(await buyProduct(PRO_PRODUCT_ID, "pro"))) return;
      if (!(await waitForPro())) setNote("Your subscription is processing. Pro will turn on in a minute or two.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function manage() {
    setError("");
    try {
      if (viaWebsite) await openUrl("/pro/portal");
      else if (!web) await Linking.openURL(MANAGE_URL);
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function restore() {
    setError("");
    setNote("");
    setBusy(true);
    try {
      await restorePurchases();
      const u = await refreshUser();
      setNote(u.subscription_tier === "pro" ? "Pro restored." : "No active subscription found for this account.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>uRezource Pro</H1>
      <Card>
        <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 6 }}>What you get</Text>
        <P>A lower flat 8% seller fee on services, rentals and guides.</P>
        <P>Read every guide in the Pro library, chosen by their authors.</P>
        <P>A Pro badge on your listings and a higher spot in search.</P>
      </Card>

      {active ? (
        <>
          <P>You're a Pro member{user?.subscription_status === "trialing" ? " (trial)" : ""}{user?.cancel_at_period_end ? ". It won't renew." : "."}</P>
          {web && !viaWebsite ? (
            <P muted>You subscribed in the iPhone or Android app, so manage it there or in your store account settings.</P>
          ) : (
            <Button title="Manage subscription" onPress={manage} variant="ghost" />
          )}
        </>
      ) : purchasesSupported || web ? (
        <>
          <Button title={`Subscribe${price ? ` for ${price}/month` : " for $7.99/month"}`} onPress={subscribe} loading={busy} />
          {!web && <Button title="Restore purchases" onPress={restore} variant="ghost" disabled={busy} />}
          <P muted>
            Pro costs {price ?? "$7.99"} per month and renews automatically until you cancel. Payment is charged to your {web ? "card" : "store account"} at
            confirmation. Cancel at least 24 hours before the renewal date{web ? " from the billing page" : " in your store account settings"}.
          </P>
        </>
      ) : (
        <P muted>Pro is available in the uRezource iPhone and Android apps and on the website.</P>
      )}

      <ErrorText>{error}</ErrorText>
      {note ? <P muted>{note}</P> : null}
      <Text style={{ color: colors.accent, marginTop: 12 }} onPress={() => Linking.openURL(LEGAL.terms)}>Terms of Use</Text>
      <Text style={{ color: colors.accent, marginTop: 8 }} onPress={() => Linking.openURL(LEGAL.privacy)}>Privacy Policy</Text>
    </Screen>
  );
}
