import React, { useState } from "react";
import * as Linking from "expo-linking";
import { StripeProvider, useStripe } from "@stripe/stripe-react-native";
import { Button, ErrorText } from "@/components/ui";
import type { PayProps } from "./PayBooking";

function Inner({ clientSecret, label, onPaid, onError }: PayProps) {
  const { initPaymentSheet, presentPaymentSheet } = useStripe();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function pay() {
    setError("");
    setBusy(true);
    try {
      const init = await initPaymentSheet({
        merchantDisplayName: "uRezource",
        paymentIntentClientSecret: clientSecret,
        returnURL: Linking.createURL("stripe-redirect"),
        applePay: { merchantCountryCode: "CA" },
        googlePay: { merchantCountryCode: "CA", currencyCode: "CAD", testEnv: __DEV__ },
      });
      if (init.error) throw new Error(init.error.message);
      const res = await presentPaymentSheet();
      if (res.error) {
        if (String(res.error.code) === "Canceled") return;
        throw new Error(res.error.message);
      }
      onPaid();
    } catch (e: any) {
      setError(e.message);
      onError?.(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button title={label} onPress={pay} loading={busy} />
      <ErrorText>{error}</ErrorText>
    </>
  );
}

export default function PayBooking(props: PayProps) {
  return (
    <StripeProvider
      publishableKey={props.publishableKey}
      merchantIdentifier="merchant.ca.urezource"
      urlScheme={Linking.createURL("")}
    >
      <Inner {...props} />
    </StripeProvider>
  );
}
