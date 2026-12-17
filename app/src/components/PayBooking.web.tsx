import React, { useMemo, useState } from "react";
import { View } from "react-native";
import { loadStripe } from "@stripe/stripe-js";
import { Elements, PaymentElement, useElements, useStripe } from "@stripe/react-stripe-js";
import { Button, ErrorText } from "@/components/ui";
import type { PayProps } from "./PayBooking";

function Form({ label, onPaid, onError }: PayProps) {
  const stripe = useStripe();
  const elements = useElements();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    if (!stripe || !elements) return;
    setError("");
    setBusy(true);
    const { error: err, paymentIntent } = await stripe.confirmPayment({
      elements,
      confirmParams: { return_url: window.location.href },
      redirect: "if_required",
    });
    setBusy(false);
    if (err) {
      const msg = err.message ?? "The payment didn't go through.";
      setError(msg);
      onError?.(msg);
    } else if (paymentIntent) {
      onPaid();
    }
  }

  return (
    <View>
      <PaymentElement />
      <View style={{ height: 8 }} />
      <Button title={label} onPress={submit} loading={busy} disabled={!stripe || !elements} />
      <ErrorText>{error}</ErrorText>
    </View>
  );
}

export default function PayBooking(props: PayProps) {
  const stripePromise = useMemo(() => (props.publishableKey ? loadStripe(props.publishableKey) : null), [props.publishableKey]);
  if (!stripePromise) return <ErrorText>Payments aren't configured yet.</ErrorText>;
  return (
    <Elements stripe={stripePromise} options={{ clientSecret: props.clientSecret, appearance: { theme: "night" } }}>
      <Form {...props} />
    </Elements>
  );
}
