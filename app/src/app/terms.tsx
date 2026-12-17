import React from "react";
import { H1, P, Screen } from "@/components/ui";

const SECTIONS: [string, string][] = [
  ["Who can use uRezource", "uRezource is a marketplace for students in Canada. You must be at least 18 years old and keep your account details accurate. You are responsible for what happens under your account."],
  ["What uRezource does", "uRezource connects people who offer services, rentals and written guides with people who want them. Unless we say otherwise, the service or item is provided by the seller, not by uRezource. Sellers decide what to offer and are responsible for doing it safely, legally and as described."],
  ["Payments and fees", "Payments for services and rentals are made through the app or website and processed by Stripe. uRezource holds the payment until the booking is complete, then sends the seller their share. After a seller marks a booking done, the customer has 48 hours to confirm it or report a problem; if they do neither, the payment is released. Fees are shown before you pay and before you list. Paying or taking payment outside uRezource is not protected, and we may remove listings and messages that ask for it."],
  ["Cancellations and refunds", "Each listing shows a cancellation policy. Refunds for cancelled bookings follow that policy. If you report a problem, uRezource reviews the booking and may release the payment, refund it, or split it."],
  ["Guides and Pro", "Guides can be free or bought once; a purchase gives you access to that guide. Purchases in the iPhone and Android apps are handled by Apple or Google, and their refund rules apply. Purchases on the website are handled by Stripe. uRezource Pro is a monthly subscription that renews automatically until you cancel; cancel in your store account settings, or from the billing page if you subscribed on the website. Guide authors are paid their share of sales and of the Pro library pool as described in the app."],
  ["Your content", "You keep ownership of what you post. You give uRezource permission to show it to other users and to host it so the service works. Do not post anything illegal, hateful, harassing, sexually explicit, misleading, or that you do not have the right to share. Guides must be your own work or work you have permission to sell."],
  ["Safety", "You can report any listing, guide, booking or person, and block people you do not want to hear from. We review reports and may remove content or suspend accounts. Meet in safe, public places when you can."],
  ["Ending your account", "You can delete your account in the app at any time. We may suspend or close accounts that break these terms or put others at risk. Money owed for completed bookings is still paid out where we can."],
  ["Limits", "uRezource is provided as is. To the extent the law allows, we are not responsible for what sellers and users do, or for indirect losses. Nothing here limits rights you have under Canadian consumer law."],
  ["Changes and contact", "We may update these terms and will tell you in the app when the changes matter. Questions: support@urezource.ca."],
];

export default function Terms() {
  return (
    <Screen scroll>
      <H1>Terms of Use</H1>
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
