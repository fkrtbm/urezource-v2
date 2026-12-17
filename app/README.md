# uRezource app (Expo)

One codebase for iOS, Android and web. Routes live in `src/app` (Expo Router).

## First run

```bash
cd app
npm install
# Packages that must match the Expo SDK version:
npx expo install expo-secure-store expo-status-bar expo-linking expo-constants expo-web-browser expo-notifications expo-image-picker expo-splash-screen react-native-screens react-native-safe-area-context @stripe/stripe-react-native
# Web card form:
npm install @stripe/stripe-js @stripe/react-stripe-js
npx expo install --fix
python3 scripts/make-placeholder-assets.py   # placeholder icons; replace with real artwork later
cp .env.example .env     # set EXPO_PUBLIC_BACKEND_URL
npx expo start
```

On a real phone, `localhost` points at the phone, so set `EXPO_PUBLIC_BACKEND_URL` to your computer's LAN address
(for example `http://192.168.1.20:8000`) or to your deployed API.

To put the app on TestFlight, follow `docs/TESTFLIGHT.md`.

## Payments

- iOS and Android use Stripe's native payment sheet (`@stripe/stripe-react-native`). It needs a development build
  (`npx expo run:ios` or `npx expo run:android`), not Expo Go.
- Web uses Stripe's Payment Element (`@stripe/react-stripe-js`).
- The backend returns the publishable key with each payment, so set `STRIPE_PUBLISHABLE_KEY` in `backend/.env`. Use test keys first.
- Apple Pay needs the merchant ID in `app.json` (`merchant.ca.urezource`) to exist in your Apple Developer account.

## Photo uploads (Cloudflare R2)

The app asks the backend for a signed URL and uploads the photo straight to your R2 bucket. In `backend/.env` set
`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` and `R2_PUBLIC_BASE_URL`
(the public address photos are served from, such as a custom domain or the bucket's public development URL).

Browsers also need a CORS policy on the bucket, or uploads from the web build fail. In the R2 bucket settings add:

```json
[
  {
    "AllowedOrigins": ["http://localhost:8081", "https://YOUR-WEB-DOMAIN"],
    "AllowedMethods": ["PUT"],
    "AllowedHeaders": ["Content-Type"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3600
  }
]
```
