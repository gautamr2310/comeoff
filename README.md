# ComeOff

Plan the ride, ride together. One codebase that runs as:

- a web app (the `www` folder, works in any phone browser), and
- native Android and iOS apps, built with Capacitor from the same `www` folder.

App ID on both stores: `in.comeoff.app` (change it in `capacitor.config.json`, `android/app/build.gradle` and `codemagic.yaml` before the first store upload if you want another; it can never change after that).

## What's in here

| Path | What it is |
| --- | --- |
| `www/index.html` | The whole app: Explore, Plan, Ride |
| `www/vendor/` | Map (Leaflet) and live-relay (MQTT) libraries, bundled so the app does not depend on a CDN |
| `www/privacy.html` | Privacy policy draft. Fill the brackets, host it, and give its link to both stores |
| `android/` | Android Studio project (permissions for location, background location, microphone already set) |
| `ios/` | Xcode project (location, background location and microphone descriptions already in Info.plist) |
| `assets/` | Source images for the app icon and splash screen |
| `codemagic.yaml` | Cloud build recipe: builds Android and iOS without a Mac and sends them to the stores' test tracks |

## Native features used

- **Background location** (`@capacitor-community/background-geolocation`): keeps sharing your position with the group when the phone is locked, with a "ComeOff ride is live" notification on Android.
- **Keep awake** (`@capacitor-community/keep-awake`): screen stays on during a ride.
- **Share** (`@capacitor/share`): the Invite button opens the native share sheet (WhatsApp etc.).
- **Microphone**: push-to-talk and hands-free voice through the in-app web view.

The same code falls back to browser features when opened as a website.

## Testing with friends (no app stores needed)

Two GitHub workflows do the work on every push to `main`:

- **Android test build** (`.github/workflows/android-test-build.yml`) builds `ComeOff.apk` and publishes it as the latest GitHub Release. Friends download it from `https://github.com/<user>/<repo>/releases/latest/download/ComeOff.apk`. Every build is signed with the same test-only key (`android/app/comeoff-test.keystore`), so new builds install over old ones. Never use that key for the Play Store.
- **Web app** (`.github/workflows/web-app.yml`) publishes the `www` folder to GitHub Pages. One-time setup: repo Settings > Pages > Source: GitHub Actions.

Share this one link with friends: `https://comeoff.in/install.html` (the old github.io address redirects there). It shows Android users the APK download and the home screen option, and iPhone users the Safari "Add to Home Screen" steps.

The repo must be public for friends to download the APK without a GitHub login. Nothing secret is in it: the Supabase key in the app is a publishable key (read-only for free rides), and the signing key is test-only.

## Launch steps (app stores)

### 1. Accounts (one-time)
- Google Play Console: https://play.google.com/console, USD 25 one-time.
- Apple Developer Program: https://developer.apple.com/programs, USD 99 a year. Enrol as an individual, or as an organisation (needs a D-U-N-S number) if the app should show a company name.
- Codemagic: https://codemagic.io, sign in with GitHub. The free tier includes monthly build minutes on Mac and Linux.
- GitHub: put this folder in a private repository (Codemagic builds from it).

### 2. Before the public release: move off the test relay
Group rides currently go through a free public MQTT test relay (`broker.emqx.io` with `broker.hivemq.com` as backup), so anyone with a ride code can see that ride. That's fine for internal testing, but not for a public store listing. Point `BROKERS` in `www/index.html` at a private broker with sign-in (for example EMQX Cloud or HiveMQ Cloud, both with free tiers), or move rides to Firebase. Then update `privacy.html` to name the provider.

### 3. Privacy policy
Fill the brackets in `www/privacy.html` and host it (for example on Netlify Drop with the `www` folder). Both stores require the link.

### 4. Android
1. Codemagic > Team settings > Code signing > Android keystores: generate a new upload keystore named `comeoff_upload_key`. Download a backup and keep it safe: losing it means you can't update the app.
2. Play Console: create the app "ComeOff". Make the first upload by hand: run the Android workflow once, download the `.aab` from the build artifacts, and upload it to Testing > Internal testing. Google requires the first upload to be manual.
3. Play Console > Setup > API access: create a Google Cloud service account with release permissions. Paste its JSON key into Codemagic as variable `GCLOUD_SERVICE_ACCOUNT_CREDENTIALS` in a group named `google_play`. After that, every build goes to internal testing automatically.
4. Fill in the store listing, content rating, Data safety form (location shared with other users, collected in background; audio used for voice; nothing sold), and the background location declaration. That declaration asks for a short video showing why the app needs background location: record a group ride with the phone locked.
5. New personal developer accounts must run a closed test with at least 12 testers for 14 days before production access. Use your riding group.

### 5. iOS
1. App Store Connect > Users and Access > Integrations: create an API key with App Manager access. Add it in Codemagic > Team settings > Integrations > Developer Portal, named `ComeOff App Store key`.
2. App Store Connect: create the app "ComeOff" with bundle ID `in.comeoff.app`. Put its Apple ID number into `APP_STORE_APPLE_ID` in `codemagic.yaml`.
3. Run the iOS workflow. Codemagic creates the signing certificate and profile, builds, and uploads to TestFlight.
4. Add testers in TestFlight. For App Review: explain that background location is used only during an active group ride. Provide a demo ride code and a note that a second phone shows the group map.

### 6. Store assets
Icon and splash screens are already generated into the native projects. You still need phone screenshots (Explore, Plan, Ride), a short description, a full description, and the privacy link.

## Turn on Google sign-in (one time, about 10 minutes)

Accounts (saved rides, group rides with RSVPs, invites, history) use Supabase Auth in the ComeOff project.
Google sign-in needs two dashboard steps only you can do, signed in as your personal Google account:

1. **Google Cloud** (console.cloud.google.com, personal account): create a project "ComeOff", open
   *APIs & Services > OAuth consent screen*, choose External, app name ComeOff, your email as support contact, save.
   Then *Credentials > Create credentials > OAuth client ID > Web application* with this
   **Authorized redirect URI**: `https://fttreqayejhsemphkqyj.supabase.co/auth/v1/callback`. Copy the Client ID and Client secret.
   While the consent screen is in "Testing", add your friends' Gmail addresses as test users, or press *Publish app*.
2. **Supabase** (ComeOff project): *Authentication > Sign In / Providers > Google*: turn on, paste the Client ID and secret, save.
   Then *Authentication > URL Configuration*: Site URL `https://comeoff.in`, and add these Redirect URLs:
   `https://comeoff.in/**` and `in.comeoff.app://auth`.

Email sign-in links work too, but Supabase's built-in mailer only sends to members of your Supabase team.
For friends to use email links, add a mail sender under *Authentication > Emails > SMTP settings* (for example Resend or Brevo).

## Turn on SMS-code sign-in

The You tab signs riders in (or up) with a 6-digit SMS code. Supabase needs an SMS provider to send the codes:

1. Create a Twilio account, upgrade it from trial, and create a Verify service (Twilio console > Verify > Services). Copy the Account SID, Auth Token and Verify Service SID.
2. Supabase dashboard > Authentication > Sign In / Providers > Phone: enable it, choose Twilio Verify, paste the three values, save.
3. Supabase > Authentication > Rate Limits: keep SMS sends low (for example 30 an hour) so nobody can run up the bill.

Twilio Verify sends to Indian numbers over its international route, so no DLT registration is needed. Until step 2 is done the app says SMS sign-in isn't switched on yet and offers Google or the email link.

## Automated checks (GitHub Actions)

- **Android test build**: builds the APK, then installs and runs it on an Android 14 emulator, checks it keeps running in the
  background, that sign-in links reach the app, and that no script errors are logged.
- **iOS simulator build**: builds the iPhone app on a Mac (no Apple account needed for the simulator), runs it, checks sign-in links.
- **Push self-test**: after every website deploy, a real Chrome subscribes on comeoff.in and must receive a pushed group message
  through Google's push service (the one Android phones use).

## Updating the app
Edit files in `www`, commit and push, then start the workflows in Codemagic. Each build bumps its own version number.

## Running locally (optional, for a developer)
```
npm install
npx cap sync
npx cap open android   # needs Android Studio
npx cap open ios       # needs a Mac with Xcode
```
Requires Node 24 or newer.
