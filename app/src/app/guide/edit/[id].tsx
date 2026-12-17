import React, { useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Switch, Text, View } from "react-native";
import { api } from "@/lib/api";
import { PRICE_TIERS, type Guide } from "@/lib/guides";
import { money } from "@/lib/format";
import { Button, Card, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const PAID_MIN = 500;

export default function EditGuide() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [g, setG] = useState<Guide | null>(null);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [tags, setTags] = useState("");
  const [price, setPrice] = useState(0);
  const [pro, setPro] = useState(false);
  const [newPrice, setNewPrice] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<Guide>(`/guides/${id}`)
      .then((x) => {
        if (x.access !== "author") throw new Error("Only the author can edit this guide");
        setG(x);
        setTitle(x.title);
        setBody(x.body ?? "");
        setTags((x.tags ?? []).join(", "));
        setPrice(x.price_cents);
        setPro(!!x.pro_library);
      })
      .catch((e) => setError(e.message));
  }, [id]);

  if (!g) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  const sold = (g.purchases ?? 0) > 0;
  const tagList = () => tags.split(",").map((t) => t.trim()).filter(Boolean);
  const validBody = body.trim().length >= (price > 0 ? PAID_MIN : 20);

  async function save() {
    setError("");
    setSaved(false);
    setBusy(true);
    try {
      const patch: Record<string, unknown> = { title: title.trim(), body: body.trim(), tags: tagList(), pro_library: price > 0 && pro };
      if (!sold && price !== g!.price_cents) patch.price_cents = price;
      await api(`/guides/${id}`, { method: "PATCH", body: patch });
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  // A sold guide keeps its price. Selling at a new price means a new listing; the old one stops selling and buyers keep access.
  async function republish() {
    setError("");
    setBusy(true);
    try {
      await api("/guides", {
        body: {
          title: title.trim(), body: body.trim(), tags: tagList(), price_cents: newPrice, pro_library: newPrice > 0 && pro,
          co_author_emails: (g!.co_authors ?? []).map((c) => c.email).filter(Boolean),
        },
      });
      await api(`/guides/${id}`, { method: "DELETE" });
      router.replace("/my-guides");
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <Screen scroll>
      <H1>Edit guide</H1>
      <Field label="Title" value={title} onChangeText={setTitle} maxLength={160} />
      <Field label="Your guide" value={body} onChangeText={setBody} multiline maxLength={20000} style={{ minHeight: 220, textAlignVertical: "top" }} />
      <Field label="Tags (comma separated)" value={tags} onChangeText={setTags} autoCapitalize="none" />

      {sold ? (
        <Card>
          <P>Price: {money(g.price_cents)}. It's locked because this guide has been bought {g.purchases} time{g.purchases === 1 ? "" : "s"}.</P>
          <P muted>To sell it at a different price, publish a new copy. This one stops selling, and everyone who bought it keeps access.</P>
          <View style={{ flexDirection: "row", flexWrap: "wrap" }}>
            <Chip label="Free" active={newPrice === 0} onPress={() => setNewPrice(0)} />
            {PRICE_TIERS.filter((p) => p !== g.price_cents).map((p) => <Chip key={p} label={money(p)} active={newPrice === p} onPress={() => setNewPrice(p)} />)}
          </View>
          <Button title="Republish at this price" onPress={republish} loading={busy} disabled={!validBody || newPrice === g.price_cents} />
        </Card>
      ) : (
        <>
          <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>Price</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
            <Chip label="Free" active={price === 0} onPress={() => { setPrice(0); setPro(false); }} />
            {PRICE_TIERS.map((p) => <Chip key={p} label={money(p)} active={price === p} onPress={() => setPrice(p)} />)}
          </View>
        </>
      )}

      {price > 0 && (
        <View style={{ flexDirection: "row", alignItems: "center", marginBottom: 12 }}>
          <Switch value={pro} onValueChange={setPro} trackColor={{ true: colors.accent }} />
          <Text style={{ color: colors.text, flex: 1, marginLeft: 10, fontSize: 13 }}>Include in the Pro library.</Text>
        </View>
      )}

      <ErrorText>{error}</ErrorText>
      {saved && <P muted>Saved.</P>}
      <Button title="Save changes" onPress={save} loading={busy && !sold} disabled={!validBody || title.trim().length < 3} />
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
