// Type contract for the payment component. Metro loads PayBooking.native.tsx on iOS/Android and
// PayBooking.web.tsx on the web; this file only exists for TypeScript and other platforms.
export type PayProps = {
  clientSecret: string;
  publishableKey: string;
  label: string;
  onPaid: () => void;
  onError?: (message: string) => void;
};

export default function PayBooking(_props: PayProps) {
  return null;
}
