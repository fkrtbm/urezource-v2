# Getting uRezource onto TestFlight (from a Mac)

TestFlight installs a real build on your iPhone, so it cannot talk to `localhost`. The API has to be online first.

## 1. Put the API online

1. Create a free MongoDB Atlas cluster, add a database user, and allow network access from anywhere
   (Render's addresses change). Copy the connection string.
2. In Render choose New > Blueprint, pick this repo (it reads `render.yaml`), and fill in the values it asks for.
   - `MONGO_URL`: the Atlas string.
   - `PUBLIC_APP_URL`: the web address of the app once it exists (use your Render URL for now).
   - Stripe: use **test mode** keys while you test.
3. When it finishes, open `https://YOUR-SERVICE.onrender.com/api/health`. It should answer `{"ok": true}`.
4. In Stripe (test mode) create two webhook endpoints:
   - `https://YOUR-SERVICE.onrender.com/api/webhooks/stripe` for `payment_intent.succeeded`, `payment_intent.payment_failed`, `charge.dispute.created`.
   - `https://YOUR-SERVICE.onrender.com/api/webhooks/stripe-connect` for `account.updated` on connected accounts.
   Put each signing secret in Render (`STRIPE_WEBHOOK_SECRET`, `STRIPE_CONNECT_WEBHOOK_SECRET`).
5. Turn on Stripe Connect in the Stripe dashboard (test mode) so sellers can onboard.

## 2. Apple setup (one time)

1. Your Apple Developer Program membership must be active.
2. In the Apple Developer site, Identifiers: confirm `ca.urezource.app` exists, and create the Merchant ID `merchant.ca.urezource` if you want Apple Pay.
3. In App Store Connect, My Apps > New App: platform iOS, bundle ID `ca.urezource.app`, any SKU.
   Keep the numeric Apple ID shown on the App Information page. EAS can use it when submitting.

## 3. Build and upload

```bash
npm install --global eas-cli
cd app
npm install
npx expo install expo-splash-screen   # if the install step in README.md was skipped
python3 scripts/make-placeholder-assets.py
eas login
eas init                               # links the app to your Expo account
eas env:create                         # name EXPO_PUBLIC_BACKEND_URL, value https://YOUR-SERVICE.onrender.com, environment production
eas build --platform ios --profile production
```

EAS asks you to sign in to your Apple account and creates the certificates and provisioning profile for you.
The first build takes a while. When it finishes:

```bash
eas submit --platform ios --latest
```

The build appears in App Store Connect > TestFlight after Apple finishes processing it.

## 4. Test on your phone

1. In App Store Connect > TestFlight, add yourself as an internal tester (you must be a user on the account).
2. Install the TestFlight app on your iPhone and accept the invite.
3. Internal testers can install without Beta App Review. Outside testers need a review.

## Known limits of this build

- No Guides, Pro subscription, in-app purchases, messaging, reviews, reports or blocking screens yet. The App Store review will need report and block tools for user-generated content before public release.
- The free Render plan sleeps when idle, so the first request after a pause is slow and automatic payouts pause.
- Add real icon and splash artwork before the App Store release; the generated ones are placeholders.
- Terms and Privacy links in the app point to `urezource.ca/terms` and `urezource.ca/privacy`. Those pages must exist.
