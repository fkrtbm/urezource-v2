import React, { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { ActivityIndicator, Text, View } from "react-native";
import { api } from "@/lib/api";
import { money } from "@/lib/format";
import { Badge, Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Item = { id: string; kind: string; cents: number; status: string; created_at: string };
type Earnings = { pending_cents: number; paid_cents: number; min_payout_cents: number; payouts_enabled: boolean; items: Item[] };

const KIND: Record<string, string> = { guide_sale: "Guide sale", pro_pool: "Pro library pool" };
const STATUS: Record<string, string> = { pending_payout: "Pending", paying: "Sending", paid: "Paid" };

export default function EarningsScreen() {
  const router = useRouter();
  const [data, setData] = useState<Earnings | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Earnings>("/my/earnings").then(setData).catch((e) => setError(e.message));
  }, []);
  useFocusEffect(load);

  if (!data) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;
  return (
    <Screen scroll>
      <H1>Guide earnings</H1>
      <Card>
        <Text style={{ color: colors.muted }}>Pending</Text>
        <Text style={{ color: colors.text, fontSize: 28, fontWeight: "800" }}>{money(data.pending_cents)}</Text>
        <Text style={{ color: colors.muted, marginTop: 8 }}>Paid out so far</Text>
        <Text style={{ color: colors.text, fontSize: 20, fontWeight: "700" }}>{money(data.paid_cents)}</Text>
      </Card>
      <P muted>Earnings are sent to your Stripe account once you have at least {money(data.min_payout_cents)} pending.</P>
      {!data.payouts_enabled && (
        <>
          <P>Set up payouts so we can send your earnings.</P>
          <Button title="Go to profile to set up payouts" onPress={() => router.push("/(tabs)/profile")} variant="ghost" />
        </>
      )}
      {data.items.map((i) => (
        <Card key={i.id}>
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
            <Text style={{ color: colors.text, fontWeight: "600" }}>{KIND[i.kind] ?? i.kind}</Text>
            <Text style={{ color: colors.text, fontWeight: "700" }}>{money(i.cents)}</Text>
          </View>
          <View style={{ flexDirection: "row", marginTop: 6 }}><Badge label={STATUS[i.status] ?? i.status} /></View>
        </Card>
      ))}
      {data.items.length === 0 && <P muted>No earnings yet.</P>}
    </Screen>
  );
}
