import React, { useEffect, useState } from "react";
import { useRouter } from "expo-router";
import { Image, Pressable, Text, View } from "react-native";
import { api } from "@/lib/api";
import { LENGTHS } from "@/lib/bookingText";
import { pickAndUploadPhotos } from "@/lib/upload";
import { Button, Card, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

type Category = { name: string; slug: string; listing_type: "service" | "rental" | "guide" };

const POLICIES: [string, string][] = [
  ["flexible", "Flexible: full refund if cancelled 24+ hours before"],
  ["moderate", "Moderate: full refund if cancelled 72+ hours before"],
  ["strict", "Strict: full refund if cancelled 7+ days before"],
];
const MAX_PHOTOS = 5;

function toCents(text: string): number | null {
  if (!text.trim()) return null;
  const n = Number(text.replace(/[$,\s]/g, ""));
  return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null;
}

export default function NewListing() {
  const router = useRouter();
  const [cats, setCats] = useState<Category[]>([]);
  const [type, setType] = useState<"service" | "rental">("service");
  const [slug, setSlug] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [minutes, setMinutes] = useState(60);
  const [location, setLocation] = useState("");
  const [policy, setPolicy] = useState("flexible");
  const [photos, setPhotos] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [status, setStatus] = useState("");

  useEffect(() => {
    api<Category[]>("/categories").then(setCats).catch((e) => setError(e.message));
  }, []);

  const options = cats.filter((c) => c.listing_type === type);
  const cents = toCents(price);
  const priceOk = cents !== null && (cents === 0 || cents >= 100) && cents <= 1_000_000;
  const valid = !!slug && title.trim().length >= 3 && description.trim().length >= 10 && priceOk;

  async function addPhotos() {
    setError("");
    setUploading(true);
    try {
      const urls = await pickAndUploadPhotos(MAX_PHOTOS - photos.length);
      setPhotos((p) => [...p, ...urls].slice(0, MAX_PHOTOS));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  }

  async function submit() {
    setError("");
    setBusy(true);
    try {
      const created = await api<{ status: string }>("/listings", {
        body: {
          title: title.trim(),
          description: description.trim(),
          category_slug: slug,
          listing_type: type,
          price_cents: cents,
          photos,
          location: location.trim() || undefined,
          cancellation_policy: policy,
          duration_minutes: type === "service" ? minutes : undefined,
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
        <H1>{status === "active" ? "Your listing is live" : "Listing saved"}</H1>
        {status === "active" && <P muted>Students at your school and beyond can find it now.</P>}
        {status === "pending_payouts" && <P muted>It will go live as soon as your payout setup is finished. Open your profile to connect your bank through Stripe.</P>}
        {status === "held" && <P muted>It's being reviewed by the uRezource team. You'll see it in My listings.</P>}
        <Button title="My listings" onPress={() => router.replace("/my-listings")} />
        {status === "pending_payouts" && <Button title="Set up payouts" onPress={() => router.replace("/profile")} variant="ghost" />}
      </Screen>
    );
  }

  return (
    <Screen scroll>
      <H1>New listing</H1>
      <View style={{ flexDirection: "row", marginBottom: 12 }}>
        <Chip label="Service" active={type === "service"} onPress={() => { setType("service"); setSlug(""); }} />
        <Chip label="Rental" active={type === "rental"} onPress={() => { setType("rental"); setSlug(""); }} />
      </View>
      <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>Category</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 12 }}>
        {options.map((c) => <Chip key={c.slug} label={c.name} active={slug === c.slug} onPress={() => setSlug(c.slug)} />)}
      </View>
      <Field label="Title" value={title} onChangeText={setTitle} maxLength={120} />
      <Field label="Description (what's included, who it's for)" value={description} onChangeText={setDescription} multiline maxLength={4000} />
      <Field
        label={type === "rental" ? "Price per day (CAD, 0 for free)" : "Price (CAD, 0 for free)"}
        value={price}
        onChangeText={setPrice}
        keyboardType="decimal-pad"
        placeholder="25"
        error={price && !priceOk ? "Enter 0, or at least $1.00" : undefined}
      />
      {type === "service" && (
        <>
          <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>How long does it take?</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 12 }}>
            {LENGTHS.map(([m, label]) => <Chip key={m} label={label} active={minutes === m} onPress={() => setMinutes(m)} />)}
          </View>
        </>
      )}
      <Field label="Where (optional)" value={location} onChangeText={setLocation} placeholder="Campus library, your place, online..." />

      <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>Cancellation policy</Text>
      {POLICIES.map(([v, label]) => (
        <Pressable key={v} onPress={() => setPolicy(v)} style={{ marginBottom: 8 }}>
          <Text style={{ color: policy === v ? colors.accent : colors.text }}>{policy === v ? "\u25cf " : "\u25cb "}{label}</Text>
        </Pressable>
      ))}

      <Text style={{ color: colors.muted, fontSize: 13, marginTop: 8, marginBottom: 6 }}>Photos ({photos.length}/{MAX_PHOTOS})</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
        {photos.map((u) => (
          <View key={u} style={{ marginRight: 8, marginBottom: 8 }}>
            <Image source={{ uri: u }} style={{ width: 80, height: 80, borderRadius: 10, backgroundColor: colors.card }} />
            <Pressable onPress={() => setPhotos((p) => p.filter((x) => x !== u))} style={{ position: "absolute", top: -6, right: -6, backgroundColor: colors.danger, borderRadius: 10, width: 20, height: 20, alignItems: "center", justifyContent: "center" }}>
              <Text style={{ color: "#fff", fontWeight: "800", fontSize: 12 }}>x</Text>
            </Pressable>
          </View>
        ))}
      </View>
      {photos.length < MAX_PHOTOS && <Button title="Add photos" onPress={addPhotos} loading={uploading} variant="ghost" />}

      <Card>
        <P muted>When someone books, uRezource holds their payment until the job is done, then pays you minus the service fee. Payments aren't made outside the app.</P>
      </Card>
      <ErrorText>{error}</ErrorText>
      <Button title="Publish listing" onPress={submit} loading={busy} disabled={!valid || uploading} />
    </Screen>
  );
}
