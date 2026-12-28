import React, { useCallback, useEffect, useState } from "react";
import { useLocalSearchParams, useRouter } from "expo-router";
import { ActivityIndicator, Linking, Text, View } from "react-native";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { API_BASE } from "@/lib/config";
import type { Booking } from "@/lib/types";
import { money } from "@/lib/format";
import { statusLabel, whenText } from "@/lib/bookingText";
import PayBooking from "@/components/PayBooking";
import { ReportBlock } from "@/components/ReportBlock";
import { Badge, Button, Card, Chip, ErrorText, Field, H1, P, Screen } from "@/components/ui";
import { colors } from "@/theme";

const TIPS = [0, 200, 500, 1000];
const REASONS: [string, string][] = [
  ["no_show", "No-show"],
  ["not_as_described", "Not as described"],
  ["quality", "Quality problem"],
  ["other", "Other"],
];
const REBOOKABLE = ["completed", "refunded", "cancelled", "declined", "expired"];

type PayInfo = { clientSecret: string; publishableKey: string; total: number };
type ReviewPart = {
  my_review: { rating: number; comment?: string | null; status: string } | null;
  they_reviewed: boolean;
  their_review: { rating: number; comment?: string | null; reviewer_name: string } | null;
  can_review: boolean;
  closes_at: string | null;
};

const starText = (n: number) => "\u2605".repeat(n) + "\u2606".repeat(5 - n);

export default function BookingScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [b, setB] = useState<Booking | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [tip, setTip] = useState(0);
  const [pay, setPay] = useState<PayInfo | null>(null);
  const [confirming, setConfirming] = useState("");
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [part, setPart] = useState<ReviewPart | null | undefined>(undefined);
  const [stars, setStars] = useState(0);
  const [comment, setComment] = useState("");

  const load = useCallback(async () => {
    const nb = await api<Booking>(`/bookings/${id}`);
    setB(nb);
    return nb;
  }, [id]);

  useEffect(() => { load().catch((e) => setError(e.message)); }, [load]);

  const completed = b?.status === "completed";
  const loadReview = useCallback(
    () => api<ReviewPart>(`/bookings/${id}/review`).then(setPart).catch(() => setPart(null)),
    [id],
  );
  useEffect(() => { if (completed) void loadReview(); }, [completed, loadReview]);

  async function act(path: string, body?: object) {
    setError("");
    setBusy(true);
    try {
      await api(`/bookings/${id}/${path}`, { method: "POST", body: body ?? {} });
      setConfirming("");
      setReporting(false);
      setPay(null);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function startPay() {
    setError("");
    setBusy(true);
    try {
      const r = await api<{ client_secret: string; publishable_key: string; total_cents: number }>(
        `/bookings/${id}/pay`, { method: "POST", body: { tip_cents: tip } });
      setPay({ clientSecret: r.client_secret, publishableKey: r.publishable_key, total: r.total_cents });
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  // Stripe tells our server the payment worked through a webhook, so give it a few seconds to arrive.
  async function afterPaid() {
    setPay(null);
    setBusy(true);
    try {
      for (let i = 0; i < 8; i++) {
        const nb = await load();
        if (nb.status !== "confirmed") break;
        await new Promise((r) => setTimeout(r, 1500));
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitReview() {
    setError("");
    setBusy(true);
    try {
      await api(`/bookings/${id}/review`, { body: { rating: stars, comment: comment.trim() || undefined } });
      setStars(0);
      setComment("");
      await loadReview();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function messageOther() {
    if (!b || !user) return;
    setError("");
    try {
      const c = await api<{ id: string }>("/conversations", { body: { recipient_id: user.id === b.provider_id ? b.customer_id : b.provider_id } });
      router.push({ pathname: "/conversation/[id]", params: { id: c.id } });
    } catch (e: any) {
      setError(e.message);
    }
  }

  function bookAgain() {
    if (!b) return;
    const tier = (b as Booking & { package_tier?: string | null }).package_tier;
    router.push({
      pathname: "/listing/[id]",
      params: { id: b.listing_id, ...(tier ? { package_tier: tier } : {}), ...(b.notes ? { notes: b.notes } : {}) },
    });
  }

  // The calendar file is fetched by the phone's browser, which can't send our sign-in header, so it gets a 10-minute link.
  async function addToCalendar() {
    setError("");
    try {
      const { token } = await api<{ token: string }>(`/bookings/${id}/calendar-link`, { method: "POST", body: {} });
      await Linking.openURL(`${API_BASE}/bookings/${id}/calendar.ics?t=${encodeURIComponent(token)}`);
    } catch (e: any) {
      setError(e.message);
    }
  }

  if (!b || !user) return <Screen>{error ? <ErrorText>{error}</ErrorText> : <ActivityIndicator color={colors.accent} style={{ marginTop: 40 }} />}</Screen>;

  const asProvider = user.id === b.provider_id;
  const otherId = asProvider ? b.customer_id : b.provider_id;
  const started = new Date(b.start_at).getTime() <= Date.now();
  const other = asProvider ? b.customer_name : b.provider_name;
  const st = b.status;

  return (
    <Screen scroll>
      <View style={{ flexDirection: "row", marginBottom: 8 }}><Badge label={statusLabel(b, asProvider)} /></View>
      <H1>{b.listing_title}</H1>
      <Text style={{ color: colors.muted, marginBottom: 4 }}>{asProvider ? "Customer" : "Seller"}: {other}</Text>
      <Text style={{ color: colors.muted, marginBottom: 12 }}>{whenText(b)}</Text>
      {b.notes ? <P muted>Notes: {b.notes}</P> : null}
      <Button title={`Message ${other}`} onPress={messageOther} variant="ghost" />
      {(st === "confirmed" || st === "paid") && !started && (
        <Button title="Add to calendar" icon="calendar-outline" onPress={addToCalendar} variant="ghost" />
      )}

      {b.amount_cents > 0 && (
        <Card>
          {asProvider ? (
            <>
              <Row label="Booking" value={money(b.amount_cents)} />
              <Row label="uRezource fee" value={`-${money(b.seller_fee_cents)}`} />
              {b.tip_cents > 0 && <Row label="Tip" value={money(b.tip_cents)} />}
              <Row label="You receive" value={money(b.net_cents)} bold />
            </>
          ) : (
            <>
              <Row label="Price" value={money(b.amount_cents)} />
              <Row label="Service fee" value={money(b.buyer_fee_cents)} />
              {b.protection_cents > 0 && <Row label="Trust & Protection" value={money(b.protection_cents)} />}
              {b.tip_cents > 0 && <Row label="Tip" value={money(b.tip_cents)} />}
              <Row label="Total" value={money(b.total_cents)} bold />
            </>
          )}
        </Card>
      )}

      <ErrorText>{error}</ErrorText>

      {/* Seller: answer a request */}
      {asProvider && st === "requested" && (
        <>
          <Button title="Accept" onPress={() => act("accept")} loading={busy} />
          <Button title="Decline" onPress={() => act("decline")} loading={busy} variant="ghost" />
        </>
      )}

      {/* Customer: pay after the seller accepts */}
      {!asProvider && st === "confirmed" && b.amount_cents > 0 && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 8 }}>Add a tip? (optional)</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
            {TIPS.map((t) => <Chip key={t} label={t === 0 ? "No tip" : money(t)} active={tip === t} onPress={() => { setTip(t); setPay(null); }} />)}
          </View>
          {pay ? (
            <PayBooking
              clientSecret={pay.clientSecret}
              publishableKey={pay.publishableKey}
              label={`Pay ${money(pay.total)}`}
              onPaid={afterPaid}
              onError={setError}
            />
          ) : (
            <Button title="Continue to payment" onPress={startPay} loading={busy} />
          )}
          <P muted>uRezource holds your payment until the booking is complete.</P>
        </Card>
      )}

      {/* Seller: mark done after the start time */}
      {asProvider && st === "paid" && (
        started
          ? <Button title="Mark as done" onPress={() => act("complete")} loading={busy} />
          : <P muted>Paid. You can mark this done once it has started.</P>
      )}
      {asProvider && st === "awaiting_release" && <P muted>The customer has until {b.release_at ? new Date(b.release_at).toLocaleString() : "48 hours from now"} to confirm or report a problem. Your payout is sent after that.</P>}

      {/* Customer: confirm or report */}
      {!asProvider && st === "awaiting_release" && <Button title="Everything went well \u2014 release payment" onPress={() => act("confirm")} loading={busy} />}
      {!asProvider && st === "paid" && started && <Button title="Release payment" onPress={() => act("confirm")} loading={busy} />}
      {!asProvider && (st === "paid" || st === "awaiting_release") && !reporting && (
        <Button title="Report a problem" onPress={() => setReporting(true)} variant="ghost" />
      )}
      {reporting && (
        <Card>
          <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 8 }}>What went wrong?</Text>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 8 }}>
            {REASONS.map(([v, l]) => <Chip key={v} label={l} active={reason === v} onPress={() => setReason(v)} />)}
          </View>
          <Field label="Details" value={note} onChangeText={setNote} multiline maxLength={2000} />
          <Button title="Send report" onPress={() => act("dispute", { reason, note: note.trim() || undefined })} loading={busy} disabled={!reason} />
          <Button title="Never mind" onPress={() => setReporting(false)} variant="ghost" />
        </Card>
      )}
      {st === "disputed" && <P muted>This booking is under review. Payment stays on hold until uRezource has looked at it.</P>}

      {/* Cancel */}
      {(st === "requested" || st === "confirmed" || st === "paid") && (
        confirming === "cancel" ? (
          <Card>
            <P>
              {st === "paid"
                ? asProvider
                  ? "The customer will get a full refund."
                  : `Your refund depends on the ${b.cancellation_policy ?? "flexible"} cancellation policy: a full refund if you cancel early enough, otherwise none.`
                : "Cancel this booking?"}
            </P>
            <Button title="Yes, cancel booking" onPress={() => act("cancel")} loading={busy} variant="danger" />
            <Button title="Keep booking" onPress={() => setConfirming("")} variant="ghost" />
          </Card>
        ) : (
          !(asProvider && st === "requested") && <Button title="Cancel booking" onPress={() => setConfirming("cancel")} variant="ghost" />
        )
      )}

      {st === "completed" && <P muted>{asProvider ? `Paid out ${money(b.payout_cents ?? b.net_cents)}.` : "This booking is complete."}</P>}
      {st === "refunded" && <P muted>Refunded {money(b.refunded_cents ?? b.total_cents)}.</P>}

      {/* Customer: start a new request for the same listing */}
      {!asProvider && REBOOKABLE.includes(st) && (
        <Button title="Book again" icon="refresh-outline" onPress={bookAgain} variant="ghost" />
      )}

      {/* Reviews: hidden until both sides have written one, or 14 days after completion */}
      {completed && part && (
        <>
          {part.their_review && (
            <Card>
              <Text style={{ color: colors.text, fontWeight: "700" }}>{part.their_review.reviewer_name} reviewed you: {starText(part.their_review.rating)}</Text>
              {part.their_review.comment ? <Text style={{ color: colors.text, marginTop: 4 }}>{part.their_review.comment}</Text> : null}
            </Card>
          )}
          {part.my_review && (
            <Card>
              <Text style={{ color: colors.text, fontWeight: "700" }}>Your review: {starText(part.my_review.rating)}</Text>
              {part.my_review.comment ? <Text style={{ color: colors.text, marginTop: 4 }}>{part.my_review.comment}</Text> : null}
              {part.my_review.status === "waiting" && (
                <P muted>{`Only you can see this for now. ${other} will see it, and you'll see theirs, once you've both written one${part.closes_at ? `, or on ${new Date(part.closes_at).toLocaleDateString()}` : ""}.`}</P>
              )}
            </Card>
          )}
          {part.can_review && (
            <Card>
              <Text style={{ color: colors.text, fontWeight: "700", marginBottom: 8 }}>{asProvider ? `How was ${other} as a customer?` : "How was it?"}</Text>
              {part.they_reviewed && <P muted>{other} has already reviewed you. Write yours to see it.</P>}
              <View style={{ flexDirection: "row", marginBottom: 8 }}>
                {[1, 2, 3, 4, 5].map((n) => <Chip key={n} label={`${n}\u2605`} active={stars === n} onPress={() => setStars(n)} />)}
              </View>
              <Field label="Comment (optional)" value={comment} onChangeText={setComment} multiline maxLength={1000} />
              <Button title="Submit review" onPress={submitReview} loading={busy} disabled={!stars} />
              <P muted>{`Reviews stay hidden until you've both written one${part.closes_at ? `, or until ${new Date(part.closes_at).toLocaleDateString()}` : ""}.`}</P>
            </Card>
          )}
          {!part.can_review && !part.my_review && <P muted>The review window for this booking has closed.</P>}
        </>
      )}

      <ReportBlock targetType="booking" targetId={b.id} subjectUserId={otherId} />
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
