# MediFind documentation

Start with the project [README](../README.md) (what MediFind is and how to run it). Live demo:
https://medifind-tzh7.onrender.com. These pages describe version **v3.2** (2026-12-31). Then:

| # | Doc | Read it to learn |
|---|---|---|
| 1 | [USER_GUIDE.md](USER_GUIDE.md) | What each user can do and the rules (approval, requests, stock status, freshness, prescription badge, alerts, demo logins) |
| 2 | [ARCHITECTURE.md](ARCHITECTURE.md) | Parts of the system, the database (ER diagram), who may open what, and security |
| 3 | [TESTING.md](TESTING.md) | How to run the 376 unit tests (27 files) and 79 browser tests (9 files), and what they cover |
| 4 | [DEPLOYMENT.md](DEPLOYMENT.md) | Environment variables, step-by-step deploy to Render (web app) + Neon (database) with the demo data, online logins, free-plan limits, backups |
| 5 | [USER_TEST.md](USER_TEST.md) | Plan for a small test with 3–5 real people, and where to write the results |
| 6 | [IMPROVEMENTS.md](IMPROVEMENTS.md) | The 37 planned improvements and the 10 v3 features: which are built and which are future work |
| 7 | [ANDROID_APK.md](ANDROID_APK.md) | The published Android app (APK, release v3.1): download, how it was made with PWABuilder, the signing key and `assetlinks.json` |
| – | [REPORT_DRAFT.md](REPORT_DRAFT.md) | Draft of the final-year project report |

Pictures: [diagrams/](diagrams/) (23 pictures, each as `.mmd` source and `.png`, made by
`scripts/render_diagrams.py`: use case, architecture, deployment, DFD level 0 and level 1, ER, class,
request and delivery sequence, activity, approval flow, Gantt chart with example dates) and
[screenshots/](screenshots/) (18 screenshots made on 2026-12-04 by `scripts/take_screenshots.py`, before
v3, so the v3 features are not in them; 01–11 laptop, 12 admin statistics, 13–18 phone).
[presentation/](presentation/) holds the Review-3 slides exactly as they were presented.

Video: [video/medifind_phone_demo.webm](video/medifind_phone_demo.webm) is a short silent phone
walkthrough, a backup if the internet fails during the demo. Make it again with
`python scripts/take_screenshots.py --video`.

Outside this folder: [MEDIFIND_PRESENTATION.md](../MEDIFIND_PRESENTATION.md) (slides outline, demo script,
likely questions) and [MEDIFIND_REVIEW.md](../MEDIFIND_REVIEW.md) (append-only log of every review
finding and fix).

Wording rule: stock is **pharmacy-reported**, "what the pharmacy last reported", never checked by MediFind.
