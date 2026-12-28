import React, { useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Listing, Quote } from "@/lib/types";
import { durationText } from "@/lib/bookingText";
import { isDate, localToIso, money } from "@/lib/format";
import { ReportBlock } from "@/components/ReportBlock";
import { Stars } from "@/components/Stars";
import { Badge, Button, Card, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

export default function ListingDetail() {
  const { id, package_tier, notes: prefillNotes } = useLocalSearchParams<{ id: string; package_tier?: string; notes?: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [listing, setListing] = useState<Listing | null>(null);
  const [tier, setTier] = useState<string>(package_tier ?? "");
  const [when, setWhen] = useState("");        // services: 2027-01-15 14:00
  const [start, setStart] = useState("");      // rentals: 2027-01-15
  const [end, setEnd] = useState("");
  const [notes, setNotes] = useState(prefillNotes ?? "");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<Listing>(`/listings/${id}`)
      .then((l) => {
        setListing(l);
        // A package from an earlier booking may have been removed since.
        setTier((t) => (t && !l.packages?.some((p) => p.tier === t) ? "" : t));
      })
      .catch((e) => setError(e.message));
    api<{ ids: string[] }>("/favorites/ids").then((r) => setSaved(r.ids.includes(id))).catch(() => {});
  }, [id]);

  if (!listing) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  // Another school's listing without Pro: the server sends a teaser (no seller, description or location).
  if ((listing as any).locked) {
    return (
      <Screen scroll>
        <H1>{listing.title}</H1>
        <Text style={{ color: colors.muted, marginBottom: 4 }}>{listing.provider_name}</Text>
        <Stars avg={listing.rating_avg} count={listing.rating_count} />
        <Text style={{ color: colors.accent, fontWeight: "800", fontSize: 18, marginVertical: 8 }}>
          {money(listing.price_cents)}{listing.listing_type === "rental" && listing.price_cents > 0 ? " / day" : ""}
        </Text>
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16, marginBottom: 4 }}>From another school</Text>
          <P muted>Listings from other schools open with uRezource Pro. Pro members can view and book across every campus.</P>
          <Button title="See uRezource Pro" icon="star" onPress={() => router.push("/pro")} />
        </Card>
      </Screen>
    );
  }

  const isRental = listing.listing_type === "rental";
  const isOwner = user?.id === listing.provider_id;
  const scheduledIso = localToIso(when);
  const ready = isRental ? isDate(start) && isDate(end) : !!scheduledIso;
  const params = () => ({
    listing_id: listing.id,
    package_tier: tier || undefined,
    ...(isRental ? { start_date: start.trim(), end_date: end.trim() } : { scheduled_at: scheduledIso ?? undefined }),
  });

  async function getQuote() {
    setError("");
    setBusy(true);
    try {
      setQuote(await api<Quote>("/bookings/quote", { query: params() }));
    } catch (e: any) {
      setQuote(null);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function request() {
    setError("");
    setBusy(true);
    try {
      await api("/bookings", { body: { ...params(), notes: notes.trim() || undefined } });
      setDone(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function messageSeller() {
    setError("");
    try {
      const c = await api<{ id: string }>("/conversations", { body: { recipient_id: listing!.provider_id } });
      router.push({ pathname: "/conversation/[id]", params: { id: c.id } });
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function toggleSaved() {
    setError("");
    try {
      const r = await api<{ favorited: boolean }>(`/favorites/${listing!.id}`, { method: "POST", body: {} });
      setSaved(r.favorited);
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <Screen scroll>
      <View style={{ flexDirection: "row", marginBottom: 8 }}>
        {listing.provider_pro && <Badge label="Pro" />}
        {listing.provider_verified && <Badge label="Verified student" />}
      </View>
      <H1>{listing.title}</H1>
      <Text style={{ color: colors.muted, marginBottom: 4 }}>
        {listing.provider_name}{listing.institution_name ? ` \u00b7 ${listing.institution_name}` : ""}
      </Text>
      <Stars avg={listing.rating_avg} count={listing.rating_count} />
      <P>{listing.description}</P>
      {listing.location ? <P muted>Where: {listing.location}</P> : null}
      {!isRental ? <P muted>Takes about {durationText(listing.duration_minutes ?? 60)}</P> : null}
      <P muted>Cancellation: {listing.cancellation_policy ?? "flexible"}</P>
      {isOwner ? (
        <Button title="Edit listing" onPress={() => router.push({ pathname: "/listing/edit/[id]", params: { id: listing.id } })} variant="ghost" />
      ) : (
        <>
          <Button title={saved ? "Saved" : "Save"} onPress={toggleSaved} variant="ghost" />
          <Button title="View seller" onPress={() => router.push({ pathname: "/user/[id]", params: { id: listing.provider_id } })} variant="ghost" />
          <Button title="Message seller" onPress={messageSeller} variant="ghost" />
        </>
      )}

      {done ? (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", fontSize: 16 }}>Request sent</Text>
          <P muted>{listing.provider_name} will get a notification. You'll be asked to pay once they accept.</P>
          <Button title="Back to browse" onPress={() => router.back()} variant="ghost" />
        </Card>
      ) : (
        <View style={{ marginTop: 12 }}>
          <H1>Book this</H1>
          {!!listing.packages?.length && (
            <View style={{ flexDirection: "row", marginBottom: 12, flexWrap: "wrap" }}>
              {listing.packages.map((p) => (
                <Chip key={p.tier} label={`${p.name} \u00b7 ${money(p.price_cents)}`} active={tier === p.tier} onPress={() => { setTier(p.tier); setQuote(null); }} />
              ))}
            </View>
          )}
          {isRental ? (
            <>
              <Field label="Start date (YYYY-MM-DD)" value={start} onChangeText={(v) => { setStart(v); setQuote(null); }} autoCapitalize="none" placeholder="2027-01-15" />
              <Field label="End date (YYYY-MM-DD)" value={end} onChangeText={(v) => { setEnd(v); setQuote(null); }} autoCapitalize="none" placeholder="2027-01-17" />
            </>
          ) : (
            <Field label="Date and time (YYYY-MM-DD HH:mm)" value={when} onChangeText={(v) => { setWhen(v); setQuote(null); }} autoCapitalize="none" placeholder="2027-01-15 14:00" />
          )}
          <Field label="Notes for the seller (optional)" value={notes} onChangeText={setNotes} multiline maxLength={1000} />
          <ErrorText>{error}</ErrorText>
          {quote && (
            <Card>
              <Row label={isRental && quote.rental_days ? `Rental (${quote.rental_days} days)` : "Price"} value={money(quote.price_cents)} />
              <Row label="Service fee" value={money(quote.buyer_fee_cents)} />
              {quote.protection_cents > 0 && <Row label="Trust & Protection" value={money(quote.protection_cents)} />}
              <Row label="Total" value={money(quote.total_cents)} bold />
              <P muted>Your payment is held by uRezource until the booking is complete.</P>
            </Card>
          )}
          <Button title="See total" onPress={getQuote} loading={busy && !quote} disabled={!ready || isOwner} variant="ghost" />
          <Button title="Send request" onPress={request} loading={busy && !!quote} disabled={!ready || !quote || isOwner} />
        </View>
      )}

      {user && !isOwner && (
        <ReportBlock targetType="listing" targetId={listing.id} subjectUserId={listing.provider_id} />
      )}
    </Screen>
  );
}

function Row({ label, value, bold }: { label: string; value: string; bold?: boolean }) {
  return (
    <View style={{ flexDirection: "row", justifyContent: "space-between", marginBottom: 6 }}>
      <Text style={{ color: bold ? colors.text : colors.muted, fontWeight: bold ? "800" : "400" }}>{label}</Text>
      <Text style={{ color: colors.text, fontWeight: bold ? "800" : "600" }}>{value}</Text>
    </View>
  );
}
