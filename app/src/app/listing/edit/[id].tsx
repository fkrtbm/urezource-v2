import React, { useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Text, View } from "react-native";
import { api } from "@/lib/api";
import { LENGTHS } from "@/lib/bookingText";
import type { Listing } from "@/lib/types";
import { Button, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function EditListing() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [location, setLocation] = useState("");
  const [isService, setIsService] = useState(false);
  const [minutes, setMinutes] = useState(60);
  const [hasPackages, setHasPackages] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<Listing>(`/listings/${id}`)
      .then((l) => {
        setTitle(l.title);
        setDescription(l.description);
        setPrice((l.price_cents / 100).toFixed(2));
        setLocation(l.location ?? "");
        setIsService(l.listing_type === "service");
        setMinutes(l.duration_minutes ?? 60);
        setHasPackages(!!l.packages?.length);
        setLoaded(true);
      })
      .catch((e) => setError(e.message));
  }, [id]);

  const cents = Math.round(parseFloat(price) * 100);
  const valid = title.trim().length > 0 && description.trim().length > 0 && Number.isFinite(cents) && cents >= 0;

  async function save() {
    setError("");
    setBusy(true);
    try {
      await api(`/listings/${id}`, {
        method: "PATCH",
        body: {
          title: title.trim(),
          description: description.trim(),
          price_cents: cents,
          location: location.trim(),
          duration_minutes: isService ? minutes : undefined,
        },
      });
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!loaded) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  return (
    <Screen scroll>
      <H1>Edit listing</H1>
      <Field label="Title" value={title} onChangeText={setTitle} maxLength={120} />
      <Field label="Description" value={description} onChangeText={setDescription} multiline maxLength={4000} style={{ minHeight: 140, textAlignVertical: "top" }} />
      <Field label="Price (CAD, per day for rentals)" value={price} onChangeText={setPrice} keyboardType="decimal-pad" />
      {hasPackages && <P muted>This price is the starting price. Package prices can't be changed here yet.</P>}
      {isService && (
        <>
          <Text style={{ color: colors.muted, fontSize: 13, marginBottom: 6 }}>How long does it take?</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
            {LENGTHS.map(([m, label]) => <Chip key={m} label={label} active={minutes === m} onPress={() => setMinutes(m)} />)}
          </View>
          <P muted>A new length applies to new bookings. Bookings already made keep their length.</P>
        </>
      )}
      <Field label="Location" value={location} onChangeText={setLocation} />
      <P muted>Changing the title or description sends the listing through review again. Photos can't be changed here yet.</P>
      <ErrorText>{error}</ErrorText>
      {saved && <P muted>Saved.</P>}
      <Button title="Save changes" onPress={save} loading={busy} disabled={!valid} />
      <Button title="Back" onPress={() => router.back()} variant="ghost" />
    </Screen>
  );
}
