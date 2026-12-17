import React, { useCallback, useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Platform, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Guide } from "@/lib/guides";
import { buyProduct, purchasesSupported } from "@/lib/purchases";
import { money } from "@/lib/format";
import { ReportBlock } from "@/components/ReportBlock";
import { Badge, Button, Card, ErrorText, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export default function GuideScreen() {
  const { id, paid } = useLocalSearchParams<{ id: string; paid?: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [g, setG] = useState<Guide | null>(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const web = Platform.OS === "web";

  const load = useCallback(async () => {
    const guide = await api<Guide>(`/guides/${id}`);
    setG(guide);
    if (guide.access === "pro") api(`/guides/${id}/content`).catch(() => {}); // counts the read for the monthly author pool
    return guide;
  }, [id]);

  useEffect(() => {
    (async () => {
      let guide = await load();
      // Back from website checkout: Stripe tells our server through a webhook, so give it a few seconds.
      for (let i = 0; paid === "1" && guide.locked && i < 10; i++) {
        await sleep(1500);
        guide = await load();
      }
    })().catch((e) => setError(e.message));
  }, [load, paid]);

  async function buy() {
    if (!g) return;
    setError("");
    setNote("");
    setBusy(true);
    try {
      if (web) {
        const r = await api<{ url: string }>(`/guides/${id}/checkout`, { method: "POST", body: {} });
        (globalThis as any).location.href = r.url;
        return;
      }
      const intent = await api<{ product_id: string }>(`/guides/${id}/purchase-intent`, { method: "POST", body: {} });
      const bought = await buyProduct(intent.product_id, "guide");
      if (!bought) return;
      // The store tells our server about the purchase through RevenueCat, so give it a moment.
      for (let i = 0; i < 10; i++) {
        const fresh = await load();
        if (!fresh.locked) return;
        await sleep(1500);
      }
      setNote("Your purchase is processing. This guide will unlock in a minute or two.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function bookmark() {
    try {
      const r = await api<{ bookmarked: boolean }>(`/guides/${id}/bookmark`, { method: "POST", body: {} });
      setSaved(r.bookmarked);
    } catch (e: any) {
      setError(e.message);
    }
  }

  if (!g) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  const isPro = user?.subscription_tier === "pro" && (user.subscription_status === "active" || user.subscription_status === "trialing");
  const isAuthor = user?.id === g.author_id;

  return (
    <Screen scroll>
      <View style={{ flexDirection: "row", marginBottom: 8 }}>
        {g.paid ? <Badge label={money(g.price_cents)} /> : <Badge label="Free" />}
        {g.pro_library && <Badge label="In Pro library" />}
        {g.access === "purchased" && <Badge label="Owned" />}
      </View>
      <H1>{g.title}</H1>
      <Text style={{ color: colors.muted, marginBottom: 4 }}>
        By <Text style={{ color: colors.accent }} onPress={() => router.push({ pathname: "/user/[id]", params: { id: g.author_id } })}>{g.author_name}</Text>
        {g.co_authors?.length ? ` with ${g.co_authors.map((c) => c.display_name).join(", ")}` : ""}
      </Text>
      {!!g.tags?.length && <Text style={{ color: colors.muted, marginBottom: 12 }}>{g.tags.map((t) => `#${t}`).join("  ")}</Text>}

      {g.locked ? (
        <>
          <P>{g.preview}...</P>
          <Card>
            <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>Unlock the full guide</Text>
            {purchasesSupported || web ? (
              <Button title={`Buy for ${money(g.price_cents)}`} onPress={buy} loading={busy} />
            ) : (
              <P muted>Buying guides is available in the uRezource iPhone and Android apps and on the website.</P>
            )}
            {g.pro_library && !isPro && <Button title="Or read it with Pro" onPress={() => router.push("/pro")} variant="ghost" />}
            <P muted>One-time purchase. You keep access to this guide.</P>
          </Card>
        </>
      ) : (
        <P>{g.body}</P>
      )}

      <ErrorText>{error}</ErrorText>
      {note ? <P muted>{note}</P> : null}
      {isAuthor && <Button title="Edit guide" onPress={() => router.push({ pathname: "/guide/edit/[id]", params: { id: g.id } })} variant="ghost" />}
      {!g.locked && <Button title={saved ? "Saved" : "Save for later"} onPress={bookmark} variant="ghost" />}

      {user && !isAuthor && (
        <ReportBlock targetType="guide" targetId={g.id} subjectUserId={g.author_id} />
      )}
    </Screen>
  );
}
