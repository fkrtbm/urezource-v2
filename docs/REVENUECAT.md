# Setting up Guides and Pro purchases (RevenueCat)

The app sells two things through the App Store and Google Play: paid Guides (one product per price tier) and the Pro
subscription. RevenueCat reports each purchase to the backend, which unlocks the Guide or turns Pro on.

## Products to create in App Store Connect

| Product ID | Type | Price (CAD) |
| --- | --- | --- |
| `ca.urezource.app.guide.299` | Consumable | 2.99 |
| `ca.urezource.app.guide.499` | Consumable | 4.99 |
| `ca.urezource.app.guide.799` | Consumable | 7.99 |
| `ca.urezource.app.guide.999` | Consumable | 9.99 |
| `ca.urezource.app.guide.1499` | Consumable | 14.99 |
| `ca.urezource.app.pro.monthly` | Auto-renewable subscription | 7.99 per month |

Guide tiers are consumables so the same tier can be bought again for a different Guide. The backend records which
Guide each purchase unlocked. Apple may question permanent unlocks sold as consumables, so check the current App Review
Guidelines (3.1.1) before submitting.

The subscription needs a subscription group, a display name, and a review screenshot of the Pro screen.

## RevenueCat

1. Create a RevenueCat project and add an iOS app with bundle ID `ca.urezource.app`. Connect your App Store Connect
   credentials as RevenueCat asks.
2. Add the six products above.
3. Copy the public iOS SDK key into `app/.env` as `EXPO_PUBLIC_REVENUECAT_IOS_KEY`, and into the EAS build environment
   with `eas env:create`.
4. Add a webhook pointing to `https://YOUR-SERVICE.onrender.com/api/webhooks/revenuecat`. Set an authorization header
   value, and put the same value in Render as `REVENUECAT_WEBHOOK_AUTH`.
5. Install the SDK: `npx expo install react-native-purchases expo-dev-client`, then make a development or TestFlight build.
   Purchases do not work in Expo Go.

## Testing

Use a sandbox Apple account (App Store Connect > Users and Access > Sandbox). Buy a Guide, then check that it unlocks.
If it stays locked, look in the `iap_unmatched` collection and the RevenueCat event log.

## Not done yet

- Buying Guides and Pro on the website. Apple's rules apply to the iOS app, so the website would need its own Stripe
  Checkout flow. The app shows a note on the web instead.
- Editing a Guide's price after it has sold, or unpublishing and republishing it at a new price.
- The payout side of Guide earnings: purchases and the monthly Pro pool are recorded as pending earnings, and nothing
  pays them out to authors yet.
