# Android app (APK) for MediFind

MediFind is a Progressive Web App (PWA). An Android app is made from it with
[PWABuilder](https://www.pwabuilder.com), which wraps the live site in a **Trusted Web Activity (TWA)**:
the app opens the site in Chrome **without a browser bar**, as long as the site proves that it trusts
the app. That proof is the file `/.well-known/assetlinks.json`, which MediFind serves from two
environment variables.

There is no separate app code. Every change to the site is in the app at once (no app update needed),
except a change to the app name, icon, package name or signing key.

## Download (published app)

The signed APK is published on GitHub Releases (v3.1):

- Direct download: https://github.com/sai99516/sushma_med/releases/download/v3.1/MediFind.apk
- Release page: https://github.com/sai99516/sushma_med/releases/tag/v3.1
- QR codes: [docs/qr/medifind_apk_download.png](qr/medifind_apk_download.png) (APK) and
  [docs/qr/medifind_live_site.png](qr/medifind_live_site.png) (website).

Only `MediFind.apk` is uploaded. The signing key (`signing.keystore`, `signing-key-info.txt`) and the
`.aab` are **never** put in Git or on GitHub (`.gitignore` blocks `*.keystore`, `*.jks`,
`signing-key-info.txt`, `*.aab`, `*.apk`). Keep the key in two safe places (a folder outside the repo
and Google Drive): without it no update of the app can be signed. The SHA-256 fingerprint in the
PWABuilder `assetlinks.json` matches the live `/.well-known/assetlinks.json`.

## 1. What the site already provides

| PWABuilder check | Where in MediFind |
|---|---|
| HTTPS | Render (https://medifind-tzh7.onrender.com) |
| Web app manifest with `id`, `name`, `short_name`, `description`, `start_url`, `scope`, `display`, `display_override`, `orientation`, `lang`, `dir`, `theme_color`, `background_color`, `categories`, `prefer_related_applications: false`, `shortcuts` | `templates/pwa/manifest.webmanifest`, served at `/manifest.webmanifest` |
| Icons: 192 and 512 px (`any`) and **maskable 192 and 512 px** | `static/images/favicon-192x192.png`, `icon-512.png`, `icon-maskable-192.png`, `icon-maskable-512.png` (the artwork stays inside the 40 % safe circle) |
| Screenshots (phone `narrow` and desktop `wide`) | `static/images/screenshots/` (made on 2026-12-31 with `python scripts/take_screenshots.py --only install`) |
| Service worker with offline support | `/sw.js` (`templates/pwa/sw.js`): offline page for pages, cache for static files; private pages and prescription photos are never cached |
| Digital Asset Links | `/.well-known/assetlinks.json` (`config/views.py`, `assetlinks_view`) |

`/.well-known/assetlinks.json` is built from:

| Variable | Value | Notes |
|---|---|---|
| `ANDROID_PACKAGE_NAME` | `app.medifind.twa` | Already set in `render.yaml`. Must be the same as the Package ID in PWABuilder. |
| `ANDROID_SHA256_FINGERPRINTS` | `AA:BB:...:FF` (32 pairs) | The SHA-256 fingerprint of the key that signs the APK. Several: comma-separated. Invalid values are ignored. Not in Git (`sync: false`). |

With no valid fingerprint the file is `[]`. The app still works, but Chrome shows a small browser bar
at the top.

## 2. Make the APK (by hand, about 15 minutes)

This is already done for the published v3.1 app. A new version of the website (for example v3.2) needs no
new APK. Follow these steps only for a new app version, with the **same signing key**.

1. Deploy the site (done: it runs from `main`). Check that `https://medifind-tzh7.onrender.com/manifest.webmanifest`
   loads. Open the site once first; the free Render service may need a minute to wake up.
2. Go to https://www.pwabuilder.com, enter `https://medifind-tzh7.onrender.com` and start. The report
   should show the manifest, the service worker and HTTPS as passed. Optional warnings (for example
   `related_applications`, `iarc_rating_id`, protocol or file handlers) do not block the Android package.
3. Choose **Package for stores → Android → Generate package** and fill in:
   - **Package ID: `app.medifind.twa`** (must match `ANDROID_PACKAGE_NAME`)
   - App name `MediFind`, launcher name `MediFind`
   - Version `1.0.0`, version code `1` (higher for an update)
   - Display mode `standalone`
   - **Location delegation: on** ("Use my location" and the delivery location need it)
   - **Signing key: "Create new"** for the very first APK only (fill in your name and organisation; PWABuilder
     makes the key). For an update choose your own existing key.
   The option names may differ a little between PWABuilder versions.
4. Download the zip. It contains (names may vary slightly):
   - `app-release-signed.apk`: install this on phones (sideloading)
   - `app-release-bundle.aab`: only for the Google Play Store
   - `signing.keystore` and `signing-key-info.txt`: **the key and its passwords**
   - `assetlinks.json`: holds the fingerprint of your key
5. **Keep `signing.keystore` and `signing-key-info.txt` safe** (two private copies, for example a
   password manager and a USB stick). Never commit them to Git. Without them you can never update the
   app; you would have to publish a new app with a new package name.

## 3. Connect the app to the site

1. Copy the fingerprint: open the `assetlinks.json` from the zip and copy the value in
   `sha256_cert_fingerprints`, or run:

   ```bash
   keytool -list -v -keystore signing.keystore -alias my-key-alias   # alias and password: signing-key-info.txt
   ```

   and copy the `SHA256:` line (32 pairs like `AB:CD:...`).
2. Render dashboard → the `medifind` service → **Environment** → set `ANDROID_SHA256_FINGERPRINTS` to
   that value → Save. Render redeploys.
3. Check `https://medifind-tzh7.onrender.com/.well-known/assetlinks.json`. It must show
   `app.medifind.twa` and your fingerprint (not `[]`).
4. Check it with Google:
   `https://digitalassetlinks.googleapis.com/v1/statements:list?source.web.site=https://medifind-tzh7.onrender.com&relation=delegate_permission/common.handle_all_urls`
   must list `app.medifind.twa`.

## 4. Install and test on a phone

1. Copy `app-release-signed.apk` to an Android phone (or `adb install app-release-signed.apk`) and allow
   "install unknown apps" for the file manager when asked. Chrome must be installed on the phone.
2. Open MediFind. It should open **without an address bar**. If a bar is shown: wait a few minutes,
   clear Chrome's data or reinstall the app, and check steps 3.3 and 3.4. A wrong fingerprint or package
   name is the usual cause.
3. Test: search, "Use my location" (allow location), log in, send a request with a prescription photo
   (the camera or gallery opens), the "Open now" filter, and offline mode (airplane mode shows the
   offline page).

## 5. Google Play Store (optional, later)

- Upload `app-release-bundle.aab` in the Play Console (a developer account costs a one-time fee).
- With **Play App Signing**, Google re-signs the app with its own key. Copy the **App signing key
  certificate SHA-256** from Play Console → Setup → App integrity, and add it to
  `ANDROID_SHA256_FINGERPRINTS` after your own: `YOUR:FINGERPRINT,PLAY:FINGERPRINT`.
- The store listing needs a privacy policy URL: `https://medifind-tzh7.onrender.com/privacy/`. Health
  apps get extra review; MediFind must keep saying that it does not sell medicines.

## 6. Limits

- The app is the website: it needs internet and the free Render service still sleeps (the first
  open can take about a minute, the app shows its splash screen meanwhile).
- No push notifications (the site has in-app notifications only).
- Updating the app itself (new icon, name or version) means building a new APK with the **same key**
  and a higher version code.
