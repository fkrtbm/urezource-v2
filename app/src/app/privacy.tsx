import React from "react";
import { H1, P, Screen } from "@/components/ui";

const SECTIONS: [string, string][] = [
  ["What we collect", "Your name, email and school email; the profile details, listings, guides, photos, reviews and messages you add; your bookings and their payment status; purchase and subscription status; and basic technical data such as your device's push notification token. Card details are entered with Stripe and never stored by uRezource."],
  ["How we use it", "To run the marketplace: create your account, verify your school email, show your listings and guides, process bookings and payouts, send receipts and notifications, keep the community safe, and answer support requests. We use automated checks, which may include third-party AI services, to help catch spam, scams and unsafe content and to suggest guide tags."],
  ["Who we share it with", "Other users see your public profile, listings, guides, reviews and the messages you send them. Service providers process data for us: Stripe (payments and payouts), Apple, Google and RevenueCat (app purchases and subscriptions), Resend (email), Cloudflare (photo storage), MongoDB and Render (database and hosting), and Expo (push notifications). We do not sell your personal information."],
  ["Where it is stored", "Our providers may store and process data outside Canada, including in the United States. They are bound to protect it."],
  ["How long we keep it", "We keep your information while your account is open. When you delete your account, we remove your profile details and sign-in, hide your listings, and anonymize your name. We keep records of bookings, payments and reports for as long as the law and fraud prevention require."],
  ["Your choices and rights", "You can edit your profile, turn notifications off, block people, and delete your account in the app. You can also ask to see, correct or delete your personal information by writing to support@urezource.ca. If you are in Canada, you also have rights under the Personal Information Protection and Electronic Documents Act and applicable provincial laws."],
  ["Age", "uRezource is for people 18 and older. We do not knowingly collect information from anyone younger."],
  ["Changes and contact", "We will update this policy as the service changes and tell you in the app when the changes matter. Contact: support@urezource.ca."],
];

export default function Privacy() {
  return (
    <Screen scroll>
      <H1>Privacy Policy</H1>
      <P muted>Last updated December 17, 2026</P>
      {SECTIONS.map(([title, text]) => (
        <React.Fragment key={title}>
          <P style={{ fontWeight: "800", marginTop: 12 }}>{title}</P>
          <P>{text}</P>
        </React.Fragment>
      ))}
    </Screen>
  );
}
