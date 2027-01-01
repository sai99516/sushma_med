# Improvements list (built and future work)

The 37 improvement ideas planned on 2026-12-04 (first kept in a loose `implementation.txt` in the
project folder; that file has been replaced by this page). **Status** says what the code does now:

- **Built**: in the app and covered by tests (details in [USER_GUIDE.md](USER_GUIDE.md) and
  [TESTING.md](TESTING.md)).
- **Partly**: the material is ready, but you still have to fill something in.
- **Future work**: not built; listed as future work in the report and the presentation.

"Before" is how the app was before these changes.

## Data

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 1 | Local area data | Shops in big cities far from Bapatla | 22 [DEMO] shops in 10 towns of Bapatla district (Bapatla, Chirala, Vetapalem, Karlapalem, Ponnur, Repalle, Nizampatnam, Suryalanka, Pittalavanipalem, Parchur) | Fits the real place of the project | Built |
| 2 | Map and distance | Map opened on a big city, 5–50 km | Map opens on Bapatla, 1, 2, 5, 10 or 25 km | A small town needs small distances | Built |
| 3 | Shop names | Real pharmacy chain brands | Made-up names marked [DEMO] | Fake stock under a real brand looks wrong | Built |
| 4 | Local details | North-Indian style names and numbers | Telugu names, local phone numbers, common medicines (ORS) | Looks real | Built |
| 5 | Price (MRP) | No price | The shop shows the price | Users care about price | Built |

## Mobile and easy access

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 6 | Phone layout | Wide tables, filters fill the screen, small buttons | Cards, folding filters, bigger buttons | Most people use phones | Built |
| 7 | Install as an app | Only a website in the browser | App icon on the phone, opens full screen (PWA) | Feels like a real app, same code | Built |
| 8 | Online link | Ran only on a laptop with commands | https://medifind-tzh7.onrender.com (Render + Neon, see [DEPLOYMENT.md](DEPLOYMENT.md)) | No setup for anyone | Built |
| 9 | Weak internet | Blank page with no internet | Simple offline page, cached CSS/JS | Internet is weak in small towns | Built |
| 10 | Bigger text | One text size | **A+** button for larger text | Helps elderly users | Built |
| 11 | Native Android app | None | Android APK made from the PWA with PWABuilder (Trusted Web Activity, no browser bar, `/.well-known/assetlinks.json`); see [ANDROID_APK.md](ANDROID_APK.md) | A "real" app without a second code base | Built (v3.1: signed APK published on GitHub Releases) |

## For customers

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 12 | Directions | Only the address | Button opens Google Maps | Easy to reach the shop | Built |
| 13 | WhatsApp | Only a call button | WhatsApp button | Everyone in India uses it | Built |
| 14 | Other brands | Only the searched brand | "Same medicine, other brands" | Buy another brand if one is out | Built |
| 15 | Open now | No opening hours | Opening hours + "Open now" badge | No trip to a closed shop | Built |
| 16 | Back-in-stock alert | Check again and again | One in-app message when the medicine returns | Saves time | Built (in-app only) |
| 17 | Telugu language | English only | – | Local people speak Telugu | Future work |
| 18 | Search suggestions | Type the full name correctly | Suggestions while typing, "Did you mean …?" | Fewer spelling mistakes | Built |
| 19 | Reminders, prescription upload, ordering | None | v3: prescription photo with a request, and home delivery by the pharmacy itself (cash on delivery). No online orders, payments or reminders | Full service, but legal rules apply | Partly (v3: photo + delivery built; reminders and online ordering are future work) |

## For pharmacy owners

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 20 | Quick stock buttons | Open a form to change stock | One tap: **+1**, **−1**, **Out of stock** | Owners are busy | Built |
| 21 | Searched but not found | Owner doesn't know the demand | "Searched nearby but not found" card | Owner knows what to buy | Built |
| 22 | Upload stock file | Add medicines one by one | Upload a CSV file (all-or-nothing) | Fast setup for a new shop | Built (CSV, not Excel) |
| 23 | Billing software link | Stock typed by hand | – | What real shops need | Future work |
| 24 | SMS alert | Only an in-app notification | – | Owners don't keep the app open | Future work |

## For the admin

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 25 | Statistics | Basic counts | Top searched medicines, unanswered requests, busy towns | Shows how the system is used | Built |
| 26 | Licence checklist | Approve with one click | Three ticks (licence, address, phone) before approving | Safer approval | Built |
| 27 | Export lists | View only on screen | CSV downloads of pharmacies, users and requests | Useful for reports | Built (CSV) |

## Safety and law (India)

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 28 | Prescription badge | No difference between medicines | "Prescription needed" for Schedule H/H1 | The law requires it for some medicines | Built |
| 29 | Dangerous medicines | No rule | Schedule X never listed | Avoids misuse | Built |
| 30 | Licence number | Stored but hidden | Shown on the shop page | Builds trust | Built |
| 31 | Privacy + delete account | No privacy page | Privacy page and "Delete my account" | India's data law (DPDP Act) | Built |
| 32 | "We don't sell" note | Not stated | Banner and footer note | Shows it is a finder, not a shop | Built |

## Project material

| # | Idea | Before | Now | Why | Status |
|---|---|---|---|---|---|
| 33 | Diagrams | Use case, architecture, ER, sequence, approval flow | Also DFD level 0/1, class and activity diagrams, deployment diagram, Gantt chart ([diagrams/](diagrams/)) | Common in project reports | Built (Gantt dates are still examples) |
| 34 | Comparison table | None | MediFind vs Jan Aushadhi Sugam, Tata 1mg, Google Maps ([REPORT_DRAFT.md](REPORT_DRAFT.md#21-comparison-with-well-known-services)) | Shows what is new | Built (check the cells before submitting) |
| 35 | User test | Only automatic tests | Plan and result tables in [USER_TEST.md](USER_TEST.md) | Real proof it works | Partly (results still to fill in) |
| 36 | Screenshots + video | Laptop screenshots | Phone screenshots 13–18, the v3 features and a backup video ([screenshots/](screenshots/), [video/](video/)) | Safe demo if the internet fails | Built |
| 37 | Test case table | Tests only in code | T1–T40 in the report, T12–T40 also in [TESTING.md](TESTING.md#3-test-cases-for-the-new-features) | Easy to show testing | Built |

**Summary (2026-12-04):** 31 built, 1 partly (35), 5 future work (11, 17, 19, 23, 24).

## v3 features (2026-12-05)

Ten more features, all built and tested (`tests/test_v3_features.py`, `e2e/test_v3.py`). Item 11
above moved from future work to built (APK released in v3.1) and item 19 to partly built.

| # | Feature | What it does |
|---|---|---|
| v3-1 | Delivery badge | Owner sets "We deliver" and a radius (1–50 km); "Home delivery up to X km" on the shop page, search results, medicine page, directory and favourites |
| v3-2 | Delivery request | "Home delivery (cash on delivery)" + address + phone + "Use my location"; only inside the radius; new statuses Out for Delivery and Delivered; "show the prescription at delivery" for Schedule H/H1; the "we don't sell" note says delivery is done by the pharmacy itself |
| v3-3 | "Open now" filter | Checkbox on medicine search and the pharmacy directory (database filter, India time; overnight and 24-hour shops handled) |
| v3-4 | "Closed today" | Owner's one-button switch; overrides the hours until midnight |
| v3-5 | Report wrong stock | Customers report a stock row; the admin sees a list and marks reports checked; the owner is notified (without the reporter's name) |
| v3-6 | Low-stock alert | Owner's minimum per item; "Below your minimum" on the dashboard and in the list |
| v3-7 | Expiry date | One date per stock row; expired stock is never shown or requestable; "Expiring in 30 days" for the owner |
| v3-8 | Favourite shops | Save/remove on the shop page; listed on the customer dashboard |
| v3-9 | Share on WhatsApp | Shop and medicine pages (the link never includes the user's location) |
| v3-10 | Prescription photo | JPG/PNG up to 8 MB (v3.2; before: 2 MB), re-saved as a small JPEG without EXIF/GPS, stored in the database (Render free has no lasting disk), visible only to the customer and that shop's owner, hidden 30 days after the request closes and deleted soon after that |

**Summary now:** 32 built + 10 v3 features built; 2 partly (19, 35); 3 future work (17, 23, 24).

## v3.2 (2026-12-31): corrections, no new features

- Prescription photos up to 8 MB with less server memory; hidden at once 30 days after the request is
  closed; demo shops warn not to send real data.
- Login: Django admin uses the normal login page with its limit; one person cannot block the login for
  everybody.
- Password reset says clearly when email is not set up; contact address on the privacy page is a setting.
- The demo data is made fresh again on every deploy, and real data is never touched.
- Django 5.2.20, correct texts and totals on the dashboards.
