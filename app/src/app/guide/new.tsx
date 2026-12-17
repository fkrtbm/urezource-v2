import React, { useState } from "react";
import { useRouter } from "expo-router";
import { Switch, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PRICE_TIERS, estimateEarnings } from "@/lib/guides";
import { money } from "@/lib/format";
import { Button, Card, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const PAID_MIN = 500;

export default function NewGuide() {
  const router = useRouter();
  const { user } = useAuth();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [tags, setTags] = useState("");
  const [price, setPrice] = useState(0);
  const [pro, setPro] = useState(false);
  const [co, setCo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  const verified = !!user?.verified_school;
  const isPro = user?.subscription_tier === "pro";
  const minBody = price > 0 ? PAID_MIN : 20;
  const valid = title.trim().length >= 3 && body.trim().length >= minBody && (price === 0 || verified);

  async function submit() {
    setError("");
    setBusy(true);
    try {
      const created = await api<{ status: string }>("/guides", {
        body: {
          title: title.trim(),
          body: body.trim(),
          tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
          price_cents: price,
          pro_library: price > 0 && pro,
          co_author_emails: co.split(",").map((e) => e.trim()).filter(Boolean),
        },
      });
      setStatus(created.status);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (status) {
    return (
      <Screen scroll>
        <H1>{status === "published" ? "Your guide is live" : "Guide saved"}</H1>
        {status !== "published" && <P muted>It's being reviewed by the uRezource team before it appears.</P>}
        <Button title="My guides" onPress={() => router.replace("/my-guides")} />
      </Screen>
    );
  }

  return (
    <Screen scroll>
      <H1>Write a guide</H1>
      <Field label="Title" value={title} onChangeText={setTitle} maxLength={160} />
      <Field label="Your guide" value={body} onChangeText={setBody} multiline maxLength={20000} style={{ minHeight: 220, textAlignVertical: "top" }} />
      <Field label="Tags (comma separated)" value={tags} onChangeText={setTags} autoCapitalize="none" placeholder="calculus, midterm, first year" />
      <Field label="Co-authors' uRezource emails (optional)" value={co} onChangeText={setCo} autoCapitalize="none" />

      <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>Price</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
        <Chip label="Free" active={price === 0} onPress={() => { setPrice(0); setPro(false); }} />
        {PRICE_TIERS.map((p) => <Chip key={p} label={money(p)} active={price === p} onPress={() => setPrice(p)} />)}
      </View>

      {price > 0 && (
        <Card>
          {!verified && <P style={{ color: colors.danger }}>Only Verified Students can sell paid guides. Verify your school email first.</P>}
          <P muted>You'd earn about {money(estimateEarnings(price, isPro))} per sale, after the app store's fee and uRezource's {isPro ? "8%" : "20%"}. This is an estimate.</P>
          <P muted>Paid guides need at least {PAID_MIN} characters. The price can't change after the first sale.</P>
          <View style={{ flexDirection: "row", alignItems: "center" }}>
            <Switch value={pro} onValueChange={setPro} trackColor={{ true: colors.accent }} />
            <Text style={{ color: colors.text, flex: 1, marginLeft: 10, fontSize: 13 }}>
              Include in the Pro library. Pro members can read it, and you earn a share of the monthly Pro pool.
            </Text>
          </View>
        </Card>
      )}

      <ErrorText>{error}</ErrorText>
      <Button title="Publish guide" onPress={submit} loading={busy} disabled={!valid} />
      {body.trim().length < minBody && body.length > 0 && <P muted>{minBody - body.trim().length} more characters needed.</P>}
    </Screen>
  );
}
