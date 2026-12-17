# Porting plan (from fkrtbm/urezource)

Auth: email and password only (school-email verification kept). No Google or Apple sign-in.

1. Backend core: core.py, models.py, email/password auth, roles, schools, listings. Replace Emergent integrations (email -> Resend, push -> Expo Push, storage -> R2, AI Match -> OpenAI). Drop the Google (Emergent) and Apple routes.
2. Bookings and fees: port fees.py (v4 only) and routes/bookings.py with Stripe Connect destination charges.
3. Messaging, offers, reviews, reports, blocks, admin.
4. Pro, Boosts, paid Guides: RevenueCat webhooks on the server grant entitlements; Stripe Checkout on web maps to the same entitlements.
5. Compliance: in-app account deletion, age gate, privacy policy and terms pages.
6. Expo app screens, then web export.
