# uRezource v2

Student marketplace for Canadian campuses. Rebuild of fkrtbm/urezource for the App Store, Google Play and the web.

## Stack
- app/  Expo (React Native + web), expo-router, TypeScript
- backend/  FastAPI + MongoDB (motor)
- Payments: Stripe Connect (services, rentals, tips) in the apps and on the web
- Pro, Boosts, paid Guides: native in-app purchase via RevenueCat in the apps; Stripe Checkout on the web

## IDs
- iOS bundle ID / Android package: ca.urezource.app
- Apple Team ID: RKZ6ZKM224

## Setup
1. cp backend/.env.example backend/.env and fill in values (never commit .env)
2. cp app/.env.example app/.env
3. Backend: cd backend && pip install -r requirements.txt && uvicorn server:app --reload
4. App: cd app && yarn && npx expo start

See docs/PORTING.md for the build order.
