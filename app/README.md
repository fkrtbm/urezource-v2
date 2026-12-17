# uRezource app (Expo)

One codebase for iOS, Android and web. Routes live in `src/app` (Expo Router).

## First run

```bash
cd app
npm install
# Adds the remaining packages at the versions that match this Expo SDK:
npx expo install expo-secure-store expo-status-bar expo-linking expo-constants expo-web-browser expo-notifications react-native-screens react-native-safe-area-context
npx expo install --fix
cp .env.example .env     # set EXPO_PUBLIC_BACKEND_URL
npx expo start
```

On a real phone, `localhost` points at the phone, so set `EXPO_PUBLIC_BACKEND_URL` to your computer's LAN address
(for example `http://192.168.1.20:8000`) or to your deployed API.

Stripe's payment sheet and in-app purchases need a development build (`npx expo run:ios`), not Expo Go.
Add `icon`, `splash` and `adaptiveIcon` images to `app.json` before submitting to the stores.
