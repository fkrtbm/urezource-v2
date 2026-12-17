# uRezource app (Expo)

One codebase for iOS, Android and web. Routes live in `src/app` (Expo Router).

## First run

```bash
cd app
npm install
# Packages that must match the Expo SDK version:
npx expo install expo-secure-store expo-status-bar expo-linking expo-constants expo-web-browser expo-notifications react-native-screens react-native-safe-area-context @stripe/stripe-react-native
# Web card form:
npm install @stripe/stripe-js @stripe/react-stripe-js
npx expo install --fix
cp .env.example .env     # set EXPO_PUBLIC_BACKEND_URL
npx expo start
```

On a real phone, `localhost` points at the phone, so set `EXPO_PUBLIC_BACKEND_URL` to your computer's LAN address
(for example `http://192.168.1.20:8000`) or to your deployed API.

## Payments

- iOS and Android use Stripe's native payment sheet (`@stripe/stripe-react-native`). It needs a development build
  (`npx expo run:ios` or `npx expo run:android`), not Expo Go.
- Web uses Stripe's Payment Element (`@stripe/react-stripe-js`).
- The backend returns the publishable key with each payment, so set `STRIPE_PUBLISHABLE_KEY` in `backend/.env`. Use test keys first.
- Apple Pay needs the merchant ID in `app.json` (`merchant.ca.urezource`) to exist in your Apple Developer account.

Add `icon`, `splash` and `adaptiveIcon` images to `app.json` before submitting to the stores.
