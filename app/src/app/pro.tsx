import React, { useEffect, useState } from "react";
import { Linking, Platform, Text } from "react-native";
import { useAuth } from "@/lib/auth";
import { LEGAL } from "@/lib/config";
import { PRO_PRODUCT_ID } from "@/lib/guides";
import { buyProduct, productPrice, purchasesSupported, restorePurchases } from "@/lib/purchases";
import { Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const MANAGE_URL = Platform.OS === "ios" ? "https://apps.apple.com/account/subscriptions" : "https://play.google.com/store/account/subscriptions";

export default function Pro() {
  const { user, refreshUser } = useAuth();
  const [price, setPrice] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const active = user?.subscription_tier === "pro" && (user.subscription_status === "active" || user.subscription_status === "trialing");

  useEffect(() => {
    productPrice(PRO_PRODUCT_ID, "pro").then(setPrice).catch(() => {});
  }, []);

  // Our server learns about the purchase through RevenueCat, so check a few times.
  async function waitForPro() {
    for (let i = 0; i < 10; i++) {
      const u = await refreshUser();
      if (u.subscription_tier === "pro") return true;
      await new Promise((r) => setTimeout(r, 1500));
    }
    return false;
  }

  async function subscribe() {
    setError("");
    setNote("");
    setBusy(true);
    try {
      if (!(await buyProduct(PRO_PRODUCT_ID, "pro"))) return;
      if (!(await waitForPro())) setNote("Your subscription is processing. Pro will turn on in a minute or two.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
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
          <P>You're a Pro member{user?.subscription_status === "trialing" ? " (trial)" : ""}.</P>
          <Button title="Manage subscription" onPress={() => Linking.openURL(MANAGE_URL)} variant="ghost" />
        </>
      ) : purchasesSupported ? (
        <>
          <Button title={`Subscribe${price ? ` for ${price}/month` : ""}`} onPress={subscribe} loading={busy} />
          <Button title="Restore purchases" onPress={restore} variant="ghost" disabled={busy} />
          <P muted>
            Pro costs {price ?? "$7.99"} per month and renews automatically until you cancel. Payment is charged to your store account at
            confirmation. Cancel at least 24 hours before the renewal date in your store account settings.
          </P>
        </>
      ) : (
        <P muted>Pro is available in the uRezource iPhone and Android apps.</P>
      )}

      <ErrorText>{error}</ErrorText>
      {note ? <P muted>{note}</P> : null}
      <Text style={{ color: colors.accent, marginTop: 12 }} onPress={() => Linking.openURL(LEGAL.terms)}>Terms of Use</Text>
      <Text style={{ color: colors.accent, marginTop: 8 }} onPress={() => Linking.openURL(LEGAL.privacy)}>Privacy Policy</Text>
    </Screen>
  );
}
