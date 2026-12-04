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
| 11 | Native Android app | None | – | A "real" app, but a second code base | Future work |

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
| 19 | Reminders, prescription upload, ordering | None | – | Full service, but legal rules apply | Future work |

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
| 33 | Diagrams | Use case, architecture, ER, sequence, approval flow | Also DFD level 0/1, deployment diagram, Gantt chart ([diagrams/](diagrams/)) | Common in project reports | Built (Gantt dates are still examples) |
| 34 | Comparison table | None | MediFind vs Jan Aushadhi Sugam, Tata 1mg, Google Maps ([REPORT_DRAFT.md](REPORT_DRAFT.md#21-comparison-with-well-known-services)) | Shows what is new | Built (check the cells before submitting) |
| 35 | User test | Only automatic tests | Plan and result tables in [USER_TEST.md](USER_TEST.md) | Real proof it works | Partly (results still to fill in) |
| 36 | Screenshots + video | Laptop screenshots | Phone screenshots 13–18 and a backup video ([screenshots/](screenshots/), [video/](video/)) | Safe demo if the internet fails | Built |
| 37 | Test case table | Tests only in code | T1–T27 in the report and [TESTING.md](TESTING.md#3-test-cases-for-the-new-features) | Easy to show testing | Built |

**Summary:** 31 built, 1 partly (35), 5 future work (11, 17, 19, 23, 24).
