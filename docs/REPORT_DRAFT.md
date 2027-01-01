# MediFind: A Location-Based Medicine Availability and Pharmacy Inventory Management System

**Draft of the final-year project report.** Places marked **[TODO]** need your own details. Follow
your university's template for the title page, certificate, declaration, acknowledgement, page numbers
and reference style.

- Student: [TODO name, roll number]
- Guide: [TODO guide name, designation]
- Department / College / University: [TODO]
- Academic year: [TODO]
- Live application: https://medifind-tzh7.onrender.com

---

## Abstract

Patients often visit several pharmacies, or phone them one by one, to find a medicine. This wastes
time, especially when the need is urgent. MediFind is a web application in which approved pharmacies
publish what they have in stock, and anyone can search for a medicine and see which nearby pharmacy
reports having it, how much, and how old that report is. Customers can send an availability request,
and the pharmacy answers once: available, partially available (with the number of units) or
unavailable. An administrator approves pharmacies, after a short licence checklist, before they
become public and keeps a history of every approval change. The demo data is set in the Bapatla area
of Andhra Pradesh (22 demo pharmacies in 10 towns of Bapatla district), where small shops are rarely online.
MediFind also shows the price, opening hours, directions and other brands of the same medicine, sends
an in-app alert when a medicine is back in stock, and can be installed on a phone as an app. Shops that
deliver can take home-delivery requests (cash on delivery, delivered by the pharmacy itself), with an
optional prescription photo that only the shop and the customer can see.

The system is built with Python and the Django web framework, uses SQLite locally and PostgreSQL in
production, and shows pharmacies on OpenStreetMap maps with Leaflet. Distance is calculated with the
Haversine formula inside the database. The application has three user roles, 12 database tables and 62
URLs, and is tested by 377 automated unit tests and 83 browser tests. It runs online on Render's free
plan with a Neon PostgreSQL database. [TODO: one sentence on what you
learned or the main result.]

**Keywords:** medicine availability, pharmacy, Django, geolocation, Haversine, web application.

---

## Chapter 1. Introduction

### 1.1 Background
[TODO: two or three paragraphs in your own words: how people look for medicines today in your
city, why it is hard for rare or urgent medicines, and why small pharmacies are not online.]

### 1.2 Problem statement
A person who needs a medicine has no simple way to know which nearby pharmacy has it in stock. They
travel from shop to shop or phone each one. Pharmacies, in turn, have no simple channel to tell people
what they stock. There is also a trust problem: the information must come only from real, approved
pharmacies, and it must be clear how old it is.

### 1.3 Objectives
1. Let anyone search medicines across approved pharmacies by name, category, city, pincode and distance.
2. Show the stock level each pharmacy reports and when it was last updated.
3. Let customers ask a pharmacy to confirm availability before they travel, and get an answer in the app.
4. Let pharmacy owners manage their own stock and answer requests.
5. Let an administrator approve or revoke pharmacies, keep a history of these changes, and manage the
   medicine catalogue.
6. Keep the system secure (roles, data isolation, safe forms) and test it automatically.

### 1.4 Scope
In scope: a web application for three roles (customer, pharmacy owner, admin) plus visitors, with
search, maps, requests, notifications, back-in-stock alerts and approval, usable on phones and
installable as a web app (PWA). Home delivery is in scope only as a request to a
pharmacy that delivers itself (cash on delivery). Out of scope: online payments and orders,
reservations, delivery by MediFind, automatic stock sync with pharmacy billing systems, SMS, a Telugu
version and a native Android app (the published Android app is an APK that wraps the website, made with PWABuilder).

### 1.5 Organisation of the report
Chapter 2 looks at existing systems. Chapter 3 lists the requirements. Chapter 4 describes the design,
Chapter 5 the implementation and Chapter 6 the testing. Chapter 7 shows the results, and Chapter 8
gives limitations, future work and the conclusion.

---

## Chapter 2. Existing systems

- **Phoning or visiting pharmacies.** The usual way. It costs time and travel, and gives no overview.
- **Online pharmacies and delivery apps.** They sell from their own warehouses or partner stores. They
  show what *they* can deliver, not what the small pharmacy around the corner has today, and delivery
  can take hours or days.
- **Pharmacy billing (POS) software.** Many pharmacies track stock in billing software, but this data
  stays inside the shop and is not visible to the public.
- **General map services.** They show where pharmacies are and their opening hours, but not which
  medicines they stock.

**Gap:** there is no simple, local, free way to see which nearby, verified pharmacy reports having a
specific medicine, together with how fresh that information is. MediFind addresses this gap.

### 2.1 Comparison with well-known services

[TODO: check every cell against the current apps before submitting; services change often. "–" means
the service does not offer this as far as we know.]

| Feature | MediFind | Jan Aushadhi Sugam app | Tata 1mg | Google Maps |
|---|---|---|---|---|
| Main purpose | Find which nearby shop reports a medicine | Find Jan Aushadhi Kendras and generic medicine prices | Order medicines online for delivery | Find places, directions |
| Stock of a specific local shop | Yes (pharmacy-reported, with "updated X ago") | – | – (own delivery stock) | – |
| Small-town shops can join for free | Yes, after admin approval | Only Jan Aushadhi Kendras | Partner shops only | Any business listing |
| Distance from the user, map | Yes | Yes (Kendra locator) | – | Yes |
| Directions and opening hours | Yes (opens Google Maps; "Open now") | Directions | – | Yes |
| Ask the shop before going | Yes (availability request, answered once) | – | – | Phone/chat only |
| Other brands of the same medicine | Yes | Generic alternatives | Yes (substitutes) | – |
| Back-in-stock alert | Yes (in-app) | – | Yes (notify me) | – |
| Sells medicines | **No** (finder only) | – (shows Kendras) | Yes | – |
| Works on weak internet / installable | Yes (PWA, offline page) | Android app | Android app | Android app |

**What is new in MediFind:** it combines the local view of a map service with the stock view of an
online pharmacy, for the small shops in the user's own town, without selling anything.

[TODO: if your university requires a literature survey, add real papers or articles you have read, with
correct references. Do not add sources you have not read.]

---

## Chapter 3. Requirements

### 3.1 Users
| User | Description |
|---|---|
| Visitor | Not logged in; can search and view pharmacies |
| Customer | Registered user who sends availability requests |
| Pharmacy owner | Registers one pharmacy, manages its stock and answers requests |
| Admin | Approves pharmacies, manages the medicine catalogue, monitors the platform |

### 3.2 Functional requirements
| ID | Requirement |
|---|---|
| FR1 | Users can register as customer or pharmacy owner, log in, log out, edit their profile and reset their password (by email, where email is set up) |
| FR2 | Anyone can search medicines by name, generic name, category, dosage form, strength, city, pincode and stock status |
| FR3 | With the user's permission, the system uses the browser location to show distances, filter by radius (1, 2, 5, 10 or 25 km) and sort by nearest |
| FR4 | Results show the pharmacy-reported stock level (In Stock, Low Stock, Out of Stock) and how long ago it was updated; reports older than 24 hours carry a warning |
| FR5 | Results, medicine pages and pharmacy pages show pharmacies on a map |
| FR6 | A customer can send an availability request (quantity and note) to an approved pharmacy that lists the medicine |
| FR7 | A pharmacy owner answers a request once: confirmed, partially available (with the number of units) or unavailable, with a message |
| FR8 | A customer can cancel a pending request; requests are cancelled automatically when the pharmacy removes the medicine or is revoked, and the reason is shown |
| FR9 | Users get in-app notifications for registration, approval changes, new requests and answers |
| FR10 | A pharmacy owner can add, update and delete stock; the stock level is set automatically from the quantity |
| FR11 | A new pharmacy is hidden until an admin approves it; the admin can revoke it with a reason; every change is kept in a history |
| FR12 | If an approved pharmacy changes its name, address or location, it goes back to pending |
| FR13 | The admin can add, edit and archive medicines, and see all users and all requests with filters |
| FR14 | Each role has its own dashboard with counts and charts |
| FR15 | Results show the pharmacy's price (MRP), opening hours with an "Open now" badge, a Directions link (Google Maps) and a WhatsApp link |
| FR16 | The medicine page lists other brands of the same medicine (same generic name and strength) |
| FR17 | A customer can ask to be told when an out-of-stock medicine is back in stock (in-app notification, sent once) |
| FR18 | The search box suggests medicine names; a search with no results offers "Did you mean …?" |
| FR19 | A pharmacy owner can change stock with one tap (+1, −1, Out of stock) and upload a CSV file of stock |
| FR20 | A pharmacy owner sees which medicines people searched for nearby but did not find |
| FR21 | The admin ticks a licence checklist before approving, sees statistics and can download CSV lists |
| FR22 | Medicines carry a drug schedule: H/H1 show a "Prescription needed" badge; Schedule X cannot be listed |
| FR23 | The site works on phones, can be installed as an app, shows an offline page, has a larger-text button, a privacy page, and customers can delete their own account |

### 3.3 Non-functional requirements
| Area | Requirement |
|---|---|
| Security | Passwords are hashed; each page checks the user's role; users can only see their own private data; forms are protected against CSRF; input is limited and validated; repeated failed logins are blocked |
| Usability | Simple pages that work on phone and desktop (cards instead of wide tables on phones); larger-text button; clear status texts; a disclaimer that stock is reported by the pharmacy and that MediFind does not sell medicines |
| Privacy | The location used for a search is not stored (a home-delivery request saves the delivery location); searches are logged without the user; a privacy page; customers can delete their account |
| Weak internet | Static files are cached by a service worker; an offline page instead of a blank screen |
| Performance | Search, distance, sorting and pagination run in the database; dashboard counts use one query |
| Reliability | Answers and cancellations cannot overwrite each other (conditional updates in transactions) |
| Maintainability | Code split into six Django apps with a service layer; automatic tests and lint |
| Portability | Runs locally with SQLite; production with PostgreSQL on a cloud host (online: Render + Neon) |

### 3.4 Hardware and software requirements
- Development: any PC (Windows, Linux or Mac) with Python 3.11, a web browser and internet (for maps
  and CSS/JS libraries). `scripts/setup.py` prepares everything with one command.
  [TODO: your laptop details, operating system, editor.]
- Server: Python 3.11, Django 5.2, Gunicorn; SQLite or PostgreSQL.
- Client: any modern web browser on a phone or computer; on Android (Chrome) it can be installed as an app.

---

## Chapter 4. System design

**Note on the diagram pictures.** Each diagram has a Mermaid source file (`.mmd`) and an up-to-date
picture (`.png`) in [docs/diagrams/](diagrams/). If you change a `.mmd` (for example the Gantt dates),
render its PNG again with `python scripts/render_diagrams.py gantt` (without a name: all diagrams). The
script uses one style for all ([mermaid.json](diagrams/mermaid.json)) and warns when the text would be
too small on an A4 page. Big diagrams are split into parts, so that the text stays readable in print.

### 4.1 Use case diagram
![Use cases, part 1](diagrams/use_case_1.png)
![Use cases, part 2](diagrams/use_case_2.png)

Figure 4.1: Use cases of the four kinds of user: visitor and customer (part 1), pharmacy owner and admin
(part 2). Sources: [use_case_1.mmd](diagrams/use_case_1.mmd), [use_case_2.mmd](diagrams/use_case_2.mmd).

### 4.1a Data flow diagrams (DFD)
![DFD level 0](diagrams/dfd_level0.png)
![DFD level 1, part 1](diagrams/dfd_level1_1.png)
![DFD level 1, part 2](diagrams/dfd_level1_2.png)
![DFD level 1, part 3](diagrams/dfd_level1_3.png)
![DFD level 1, part 4](diagrams/dfd_level1_4.png)

- Level 0 (context diagram, source [dfd_level0.mmd](diagrams/dfd_level0.mmd)): MediFind
  is one process; visitors, customers, pharmacy owners and the admin send data in and get data out.
- Level 1: seven processes and the 12 tables (D1 to D12) they read and write, in four parts:
  1.0 register and log in, 2.0 approve pharmacy ([part 1](diagrams/dfd_level1_1.mmd));
  3.0 manage catalogue and stock, 4.0 search medicines ([part 2](diagrams/dfd_level1_2.mmd));
  5.0 handle requests and delivery ([part 3](diagrams/dfd_level1_3.mmd));
  6.0 alerts, favourites and reports, 7.0 dashboards and statistics ([part 4](diagrams/dfd_level1_4.mmd)).

Figure 4.1a: Data flow diagrams, level 0 and level 1.

### 4.2 Architecture
![Architecture diagram](diagrams/architecture.png)

Figure 4.2: System architecture. The browser sends an HTTP request; Django routes it to a view in one
of six apps; the view checks the user's role, calls a service for the business rules, reads or writes
the database through Django's ORM, and returns an HTML page. CSS/JS libraries and map tiles are
loaded by the browser from CDNs and OpenStreetMap.

| App | Responsibility |
|---|---|
| accounts | Users, roles, registration, login, profile, notifications page |
| medicines | Medicine catalogue and search |
| pharmacies | Pharmacies, approval and its history, distance calculation, admin pages |
| inventory | Stock of each medicine at each pharmacy |
| requests_app | Availability requests and notifications |
| dashboard | Home page, the three dashboards, admin statistics and CSV exports |

Source: [architecture.mmd](diagrams/architecture.mmd).

### 4.2a Deployment diagram
![Deployment diagram](diagrams/deployment.png)

Figure 4.2a: Where each part runs. The user's browser (or the installed app with its service worker)
talks over HTTPS to Gunicorn and Django on a Render web service in the Singapore region (closest to
India), which uses an external Neon PostgreSQL database (also Singapore, connected over SSL). A push to GitHub runs `build.sh` (install,
collectstatic, migrate, and demo data when `DEMO_SEED=True`). Google Maps and WhatsApp are only links.
The live application is at https://medifind-tzh7.onrender.com. Source:
[deployment.mmd](diagrams/deployment.mmd).

### 4.3 Database design
![ER diagram, overview](diagrams/er_overview.png)
![ER diagram, part 1](diagrams/er_part1.png)
![ER diagram, part 2](diagrams/er_part2.png)
![ER diagram, part 3](diagrams/er_part3.png)

Figure 4.3: Entity-relationship diagram (12 tables): the links between the tables (overview), accounts and
pharmacies (part 1), medicines, stock and searches (part 2), requests and messages (part 3). SearchLog
has no link to another table, so it is only in part 2. Sources: [er_overview.mmd](diagrams/er_overview.mmd),
[er_part1.mmd](diagrams/er_part1.mmd), [er_part2.mmd](diagrams/er_part2.mmd),
[er_part3.mmd](diagrams/er_part3.mmd).

| Table | Purpose |
|---|---|
| User | All accounts, with a role (customer, pharmacy owner, admin) |
| Pharmacy | One pharmacy per owner, with address, pincode, coordinates and approval status |
| PharmacyApprovalLog | History of approval changes: who, when, from/to status, reason |
| FavouritePharmacy | A shop saved by a customer (one per customer and pharmacy) |
| Medicine | The shared medicine catalogue, with the drug schedule (OTC, H, H1, X) |
| SearchLog | One row per search with words (first page only): words, town, number of in-stock results, time (no user stored) |
| Inventory | Quantity and price (MRP) of one medicine at one pharmacy, with automatic stock status and last update time |
| StockReport | A customer's "wrong stock" report about one stock row, closed by the admin |
| AvailabilityRequest | A customer's question to a pharmacy and the pharmacy's answer, with the delivery details |
| PrescriptionImage | The prescription photo of a request (one per request), stored as a small JPEG |
| Notification | In-app messages to users |
| StockAlert | A customer's "tell me when this medicine is back in stock" (one per customer and medicine) |

The Pharmacy table also has opening and closing times (for the "Open now" badge),
the "Closed today" date and the delivery radius. The Inventory table also has a minimum stock and an expiry date.

Important constraints: a pharmacy lists each medicine only once; the licence number is unique; a
pharmacy or medicine that has requests cannot be deleted, so the request history is kept.

### 4.3a Class diagram
![Class diagram, part 1](diagrams/class_part1.png)
![Class diagram, part 2](diagrams/class_part2.png)
![Class diagram, part 3](diagrams/class_part3.png)

Figure 4.3a: The 12 model classes with their main fields, methods and links: accounts and pharmacies
(part 1), medicines and stock (part 2), requests and messages (part 3). Sources:
[class_part1.mmd](diagrams/class_part1.mmd), [class_part2.mmd](diagrams/class_part2.mmd),
[class_part3.mmd](diagrams/class_part3.mmd).

### 4.4 Request flow
![Request sequence diagram](diagrams/request_sequence.png)
![Delivery sequence diagram](diagrams/delivery_sequence.png)

Figure 4.4: A customer sends a request, the owner answers once, the customer is notified; below, the two
delivery steps after a "confirmed" or "partial" answer with home delivery. Sources:
[request_sequence.mmd](diagrams/request_sequence.mmd), [delivery_sequence.mmd](diagrams/delivery_sequence.mmd).

### 4.4a Activity diagrams
![Activity: customer finds a medicine](diagrams/activity_customer_1.png)
![Activity: customer requests a medicine](diagrams/activity_customer_2.png)
![Activity: owner answers a request](diagrams/activity_owner.png)

Figure 4.4a: The customer finds a medicine (part 1) and requests it (part 2); the owner answers a request,
with home delivery. Sources: [activity_customer_1.mmd](diagrams/activity_customer_1.mmd),
[activity_customer_2.mmd](diagrams/activity_customer_2.mmd), [activity_owner.mmd](diagrams/activity_owner.mmd).

### 4.5 Pharmacy approval
![Approval flow](diagrams/approval_flow.png)

Figure 4.5: Approval states of a pharmacy. Only approved pharmacies are public. Before approving, the
admin ticks three checks: licence, address and phone.

### 4.6 Project plan (Gantt chart)
![Gantt chart](diagrams/gantt.png)

Figure 4.6: Project plan from analysis to delivery. Source: [gantt.mmd](diagrams/gantt.mmd). [TODO: the
dates are examples; replace them in `gantt.mmd` with your real schedule and render the PNG again.]

---

## Chapter 5. Implementation

### 5.1 Technology stack
| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.11 | Readable, large ecosystem |
| Web framework | Django 5.2 | Built-in login, admin, ORM, forms and security features |
| Database | SQLite (local), PostgreSQL on Neon (production, SSL) | No setup locally; robust in production; Neon's free plan does not expire |
| Front end | Django templates, Bootstrap 5, Bootstrap Icons | Server-rendered pages that work on phones |
| Installable app | Web app manifest and a service worker (PWA) | One code base for browser and phone app; offline page |
| Maps | Leaflet with OpenStreetMap tiles | Free and open map data |
| Charts | Chart.js (loaded only on the dashboards) | Simple charts on the dashboards |
| Testing | Django test framework, Playwright with pytest | Unit tests and real browser tests |
| Deployment | Gunicorn, WhiteNoise, Render free web service (`render.yaml`, Singapore region) | Simple free cloud deployment close to India |

### 5.2 Code structure
Every app has `models.py` (tables), `urls.py` (addresses), `views.py` (request handling and role
check), `services.py` (business rules), `forms.py` (input validation) and HTML templates. Keeping the
rules in services makes them easy to test.

### 5.3 Search
The search starts from stock rows of approved pharmacies and active medicines, applies the text search
(name, generic name, strength, form, category, description, pharmacy name) and the filters, and sorts
by a stock rank: In Stock, then Low Stock, then Out of Stock, and within each group the most recently
updated first. Results are paginated (10 per page) in the database. While typing, the search box
suggests medicine names; a search with no results offers close spellings ("Did you mean
paracetamol?", using Python's `difflib`). Each search with words is logged once, without the user (words, town, number
of in-stock results), so a pharmacy owner can see what people nearby searched for but did not find with their filters,
and the admin can see the top searches.

### 5.4 Distance (Haversine formula)
The straight-line distance *d* between the user (φ1, λ1) and a pharmacy (φ2, λ2), in radians, on a
sphere of radius R = 6371 km:

```
a = sin²((φ2 − φ1) / 2) + cos φ1 · cos φ2 · sin²((λ2 − λ1) / 2)
d = 2 · R · asin(√a)
```

The formula is written once in Python and once as a database expression, so the database can filter by
radius and sort by distance before paginating. A quick latitude/longitude box removes far-away
pharmacies first. The user's location is taken from the browser only after permission. A search does not
store it; a home-delivery request saves the delivery location.

### 5.5 Stock status and freshness
When stock is saved, the status is set automatically: more than 10 units = In Stock, 1–10 = Low Stock,
0 = Out of Stock. The time since the last update decides the wording: within 24 hours, 24–48 hours, or
over 48 hours ("confirm before visiting"). Owners can also change stock with one tap (+1, −1, Out of
stock) or upload a CSV file (at most 1 MB and 1000 rows). The upload is all-or-nothing: if one row is
wrong, nothing is imported and the wrong rows are listed.

### 5.5a Back-in-stock alerts
A customer can press "Notify me when back in stock" on a medicine that no shop has. When an approved
pharmacy's stock of that medicine goes from 0 (or a new row) to more than 0, `Inventory.save()` calls
`send_back_in_stock_alerts()`. It sends one in-app notification to each waiting customer ("… is back in
stock at … (pharmacy-reported)") and deletes the alerts, so each alert is sent once. This works for the
stock form, the quick buttons and the CSV upload.

### 5.5b Medicines that need a prescription
Each medicine has an Indian drug schedule: OTC, H, H1 or X. For Schedule H/H1 medicines MediFind shows
only the availability and a "Prescription needed" badge, not advertising; Schedule X cannot be listed
(the catalogue form and Django admin refuse it, and public pages exclude it). The site also says
clearly that MediFind is a finder and does not sell medicines.

### 5.6 Pharmacy approval
A new pharmacy starts as Pending and is not public. The admin approves or revokes it with separate
buttons; clicking twice changes nothing. Revoking cancels the pharmacy's pending requests and notifies
the customers. If an approved pharmacy changes its name, address or location, it goes back to Pending.
Every change is stored in the approval history with who, when and an optional reason. Approving
needs three ticks (licence, address, phone); the ticks are saved in the history reason. Changing only
the opening hours does not need a new approval.

### 5.7 Availability requests
Before a request is saved, the system checks that the pharmacy is approved and lists the medicine, that
the customer has no other pending request for the same medicine there, and that the customer has sent
fewer than 10 requests in the last hour. The answer is saved with a conditional update
("change only if the status is still pending"), so a request is answered only once, and an answer and a
cancellation at the same moment cannot overwrite each other. A partial answer stores how many units are
available (between 1 and the requested quantity minus 1).

### 5.8 Security
Role decorators protect every page; private data is always looked up together with its owner, so
another user's data gives "not found". Forms use CSRF tokens; data-changing actions accept only POST.
Map popups insert text safely to prevent script injection. After 5 failed logins for one username from one
address, the login is blocked for 15 minutes; Django admin uses the same login page. Prescription photos (at
most 8 MB) are checked before they are loaded, saved again without hidden data such as the location, and
shown only to the customer and the shop; 30 days after the request is closed they are no longer shown and are
deleted. Production settings are safe by default (HTTPS, secure cookies, no debug pages). New in this
version:
- CSV upload: at most 1 MB and 1000 rows, all-or-nothing.
- CSV export: cells that start like a formula (`=`, `+`, `-`, `@`) get a `'` in front, so a spreadsheet
  does not run them; the users list has no password column.
- The service worker never caches HTML pages, only static files and the offline page.
- Deleting an account needs the password again and a POST; a GET deletes nothing.
- The search log stores no user.
- The licence number is now shown on the pharmacy's own page, to build trust (the student's decision,
  reversing an earlier review point). It is still not searchable, and it is unique, so one licence
  cannot be used for a second pharmacy.

### 5.9 Phone, weak internet and privacy
On phones, wide tables become cards with labels, the search filters fold behind one button, and buttons
are large enough for a thumb. An "A+" button makes the text larger and is remembered. The site can be
installed on a phone (web app manifest and icons) and opens full screen. A service worker keeps the
CSS/JS files so pages load faster on weak internet; with no internet it shows an offline page instead of
a blank screen. A privacy page explains what is stored (India's DPDP Act 2023), and a customer can delete
their own account.

[TODO: add short code excerpts if your university asks for them, for example the Haversine function
in `pharmacies/services.py` and the answer logic in `requests_app/services.py`.]

---

## Chapter 6. Testing

### 6.1 Approach
- **Unit and integration tests** (377 tests in 27 files) use Django's test client to call pages and
  check the responses and the database.
- **Browser tests** (83 tests in 9 files) start the real application on a temporary database and use
  Playwright to click through it in Chromium like a user. A test fails on any browser console error or
  unexpected error response.
- **Lint** with ruff, and a GitHub Actions workflow that runs everything on every push.

### 6.2 Sample test cases
| ID | Test case | Expected result | Result |
|---|---|---|---|
| T1 | Search "Dolo" | Only approved pharmacies, In Stock first | Pass |
| T2 | Search with location and 5 km radius | Only pharmacies within 5 km, nearest first | Pass |
| T3 | Customer requests a medicine the pharmacy does not list | Request refused with a message | Pass |
| T4 | Second pending request for the same medicine and pharmacy | Refused | Pass |
| T5 | Owner answers a request twice | Second answer refused | Pass |
| T6 | Owner answers "partially available" with 60 of 100 | Customer sees "60 of 100 available" | Pass |
| T7 | Owner opens another pharmacy's stock or request by URL | 404 Not Found | Pass |
| T8 | Customer opens an admin page | Redirected with a message | Pass |
| T9 | Admin revokes a pharmacy with pending requests | Requests cancelled, customers notified, reason shown | Pass |
| T10 | Pharmacy name contains HTML/script code | Shown as text on maps, never run | Pass |
| T11 | Six wrong passwords for one account | Blocked with HTTP 429 | Pass |
| T12 | Stock has an MRP of Rs. 32.50 | "MRP ₹32.50" on search, medicine and pharmacy pages | Pass |
| T13 | Open a shop with coordinates | "Directions" opens Google Maps at the shop | Pass |
| T14 | Shop with a 10-digit mobile number | WhatsApp link with "Hi, is Dolo 650 available?"; none for a landline | Pass |
| T15 | Medicine page of Dolo 650 | Calpol 650 listed under other brands, with the number of shops | Pass |
| T16 | Shop open 8 AM – 10 PM | Hours and an "Open now" / "Closed now" badge | Pass |
| T17 | Alert on, then stock goes from 0 to more than 0 | One "back in stock" notification; not sent twice | Pass |
| T18 | Type "paracet"; search "paracetmol" | Name suggestions; "Did you mean paracetamol?" | Pass |
| T19 | Owner taps +1, Out of stock, −1 | Quantity 2, then 0; never below 0 | Pass |
| T20 | CSV file with one wrong row | Nothing imported; the wrong rows are listed | Pass |
| T21 | Admin approves with only two of three checks | Refused; pharmacy stays Pending | Pass |
| T22 | Admin exports users; a name starts with "=" | No password column; the cell is escaped with `'` | Pass |
| T23 | Admin adds a Schedule X medicine | Refused; Schedule X is never public | Pass |
| T24 | Schedule H medicine in stock | "Prescription needed" badge | Pass |
| T25 | Delete account with a wrong password | Nothing deleted; right password deletes the account and its data | Pass |
| T26 | No internet, open a page | "You are offline" page | Pass |
| T27 | Phone screen (375px) | Cards instead of tables, folding filters, no sideways scrolling | Pass |
| T28 | Shop delivers 5 km; customer 1.7 km away asks for delivery | Request saved with address and phone; owner notified | Pass |
| T29 | Customer 22 km away asks for delivery | Refused; nothing saved | Pass |
| T30 | Owner marks Delivered before Out for delivery | Refused; steps kept in order | Pass |
| T31 | "Open now only" at 12:00 and 23:00 | Only shops open at that time | Pass |
| T32 | Owner taps "Closed today" | "Closed today" badge; left out of "Open now" | Pass |
| T33 | Customer reports wrong stock | Owner told what (not who); admin sees the report | Pass |
| T34 | Stock row expired yesterday | Never shown as available; request refused | Pass |
| T35 | Quantity 20, minimum 25 | "Below your minimum" on the dashboard | Pass |
| T36 | Upload a large phone photo with EXIF | Saved as JPEG, at most 1600 px, no EXIF | Pass |
| T37 | File over 8 MB, fake .jpg, GIF | Refused with a clear message | Pass |
| T38 | Other users and the admin open a prescription photo | 404; only the customer and the shop owner see it | Pass |
| T39 | Demo-data filler run twice | Only empty [DEMO] fields filled; second run changes nothing | Pass |
| T40 | `/.well-known/assetlinks.json` | `[]` without a fingerprint; package and fingerprint with one | Pass |

Table 6.1: Sample test cases. The automated test behind each case T12–T40 (file and test name) is
listed in [TESTING.md, section 3](TESTING.md#3-test-cases-for-the-new-features).

### 6.3 Results
Test counts: 377 unit tests (27 files) and 83 browser tests (9 files).

All 377 unit tests (on SQLite) and all 83 browser tests passed on 2026-12-31 on the final code of v3.2 (branch `final/v3.2`); ruff, `manage.py check`, `makemigrations --check` and the doc link check were clean. Before the last small page fixes, the 376 unit tests of that time also ran on PostgreSQL 17.12. One failed, because of the test and not the app (it read the index names from a table that only SQLite has); after the correction it passed there too. The upgrade was also tested on PostgreSQL: a database made with the code of `main`, with demo data 40 days old and one real shop and customer, was migrated and refreshed twice; the demo data was recent again, the real rows were unchanged and there were no double rows.

Earlier, manual testing found seven more issues (for example the map tiles were refused by
OpenStreetMap and cancelled requests showed the wrong reason); all were fixed and covered by new tests.
[TODO: add your own manual testing notes, devices and browsers you tried.]

### 6.4 User test
Automatic tests cannot show whether real people find MediFind easy. The plan for a short test with 3–5
people (tasks, consent, result table, questions) is in [USER_TEST.md](USER_TEST.md).

[TODO: results of the user test: how many people, how many tasks each finished alone, the main
problems and what you changed. Copy the result table from USER_TEST.md.]

---

## Chapter 7. Results

The screenshots show the demo data of version v3.2 and were made on 2026-12-31 with
`python scripts/take_screenshots.py`. The address, phone number and prescription in them are made up.

| Figure | Screen |
|---|---|
| ![Home page](screenshots/01_home.png) | 7.1 Home page |
| ![Search results on the map, with the visitor's location](screenshots/02_search_results_map.png) | 7.2 Search results on the map, with the visitor's location |
| ![Medicine page](screenshots/03_medicine_detail_distances.png) | 7.3 Medicine page: shops with distance, price, "Open now" and time of the last report |
| ![A wrong spelling](screenshots/19_did_you_mean.png) | 7.4 A wrong spelling: "Did you mean paracetamol?" |
| ![Sign-in page (the role comes from the account)](screenshots/20_sign_in.png) | 7.5 Sign-in page (the role comes from the account) |
| ![Registration of a customer](screenshots/21_register_customer.png) | 7.6 Registration of a customer |
| ![Registration of a pharmacy](screenshots/22_register_pharmacy_account.png) | 7.7 Registration of a pharmacy: the owner's account |
| ![Registration of a pharmacy](screenshots/22_register_pharmacy_store.png) | 7.8 Registration of a pharmacy: the shop |
| ![Password reset message on a site without email](screenshots/23_password_reset_message.png) | 7.9 Password reset message on a site without email |
| ![Page not found](screenshots/11_page_not_found.png) | 7.10 Page not found |
| ![Customer dashboard](screenshots/24_customer_dashboard.png) | 7.11 Customer dashboard |
| ![Favourite shops on the dashboard](screenshots/25_favourite_shops.png) | 7.12 Favourite shops on the dashboard |
| ![Request form](screenshots/04_customer_request_form.png) | 7.13 Request form |
| ![Request with home delivery (made-up address)](screenshots/26_home_delivery_request.png) | 7.14 Request with home delivery (made-up address) |
| ![Prescription photo field with the warning of a demo shop](screenshots/27_prescription_photo_warning.png) | 7.15 Prescription photo field with the warning of a demo shop |
| ![My Requests with a partial answer and a delivery](screenshots/05_my_requests_partial.png) | 7.16 My Requests with a partial answer and a delivery |
| ![Back-in-stock alert for a medicine that no shop has (Lantus Solostar)](screenshots/31_back_in_stock_alert.png) | 7.17 Back-in-stock alert for a medicine that no shop has (Lantus Solostar) |
| ![Report wrong stock](screenshots/32_report_wrong_stock.png) | 7.18 Report wrong stock |
| ![Pharmacy dashboard](screenshots/06_pharmacy_dashboard.png) | 7.19 Pharmacy dashboard |
| ![Closed today switch and stock checks](screenshots/36_owner_stock_checks.png) | 7.20 "Closed today" switch and stock checks: below minimum, expired, expiring soon |
| ![Stock list with expiry and Below your minimum labels](screenshots/34_stock_list_low_and_expiry.png) | 7.21 Stock list with expiry and "Below your minimum" labels |
| ![Upload of stock as a CSV file](screenshots/35_csv_upload.png) | 7.22 Upload of stock as a CSV file |
| ![Request inbox](screenshots/07_pharmacy_inbox.png) | 7.23 Request inbox |
| ![Delivery details and prescription photo (a generated test picture)](screenshots/28_owner_sees_delivery_and_photo.png) | 7.24 Delivery details and prescription photo (a generated test picture) |
| ![Delivery step 1](screenshots/29_delivery_step_1.png) | 7.25 Delivery step 1: mark out for delivery |
| ![Delivery step 2](screenshots/30_delivery_step_2.png) | 7.26 Delivery step 2: mark delivered |
| ![Admin dashboard](screenshots/08_admin_dashboard.png) | 7.27 Admin dashboard |
| ![Pharmacy verification with the three checks](screenshots/09_pharmacy_verification.png) | 7.28 Pharmacy verification with the three checks |
| ![Approval history of a pharmacy](screenshots/10_approval_history.png) | 7.29 Approval history of a pharmacy |
| ![Admin statistics (top searches, unanswered requests, busy towns)](screenshots/12_admin_statistics.png) | 7.30 Admin statistics (top searches, unanswered requests, busy towns) |
| ![Wrong-stock reports](screenshots/33_admin_stock_reports.png) | 7.31 Wrong-stock reports |
| ![Home page on a phone](screenshots/13_phone_home.png) | 7.32 Home page on a phone |
| ![Search results on a phone](screenshots/14_phone_search_results.png) | 7.33 Search results on a phone |
| ![Medicine page on a phone](screenshots/15_phone_medicine_detail.png) | 7.34 Medicine page on a phone |
| ![Pharmacy page on a phone (hours, Open now, licence number)](screenshots/16_phone_pharmacy_detail.png) | 7.35 Pharmacy page on a phone (hours, "Open now", licence number) |
| ![Owner's stock list on a phone with the quick buttons](screenshots/17_phone_stock_quick_buttons.png) | 7.36 Owner's stock list on a phone with the quick buttons |
| ![Offline page on a phone](screenshots/18_phone_offline_page.png) | 7.37 Offline page on a phone |

**Backup video:** [docs/video/medifind_phone_demo.webm](video/medifind_phone_demo.webm) is a short silent
recording of MediFind on a phone screen, made with `python scripts/take_screenshots.py --video`. Use it
if the internet fails during the presentation.

[TODO: in the Word/PDF report, put each screenshot on its own line with a caption and one or two
sentences explaining what it shows.]

---

## Chapter 8. Limitations, future work and conclusion

### 8.1 Limitations
- Stock is pharmacy-reported; the system cannot check it, and a result is not a reservation.
- Stock changes only when the owner updates it (form, quick buttons or CSV upload; no automatic sync).
- Distance is a straight line, not road distance; pharmacies without coordinates have no distance.
  The Directions link hands over to Google Maps.
- Notifications (including back-in-stock alerts) are in-app only; the user must open MediFind.
- English only.
- The Android app is the website in a Trusted Web Activity (PWABuilder), not a native app; the offline
  page shows no stock.
- One opening time per day (no weekly timetable or holidays); owners can only mark "Closed today".
- The login rate limit works per server process.
- No online payment, ordering or reservation; delivery is arranged and done by the pharmacy (cash on
  delivery), and the delivery radius is a straight line.

### 8.2 Future work
Already done in this version (and so no longer future work): installable app, directions,
in-app back-in-stock alerts, and in v3 expiry dates, home delivery by the pharmacy, prescription photos,
"Open now", favourites and an Android APK (the full list of 37 ideas with their status is in
[IMPROVEMENTS.md](IMPROVEMENTS.md)). Still to do:
- Telugu language for the main pages (most local users speak Telugu).
- Publish the Android app (APK) in the Play Store.
- SMS alerts to owners for new requests and to customers for answers and restocks.
- Connect to pharmacy billing software for automatic stock updates.
- Medicine reminders and online ordering/payment, only after checking the legal rules for online
  medicine sales in India.
- Road distance instead of straight-line distance.
- Stock history; a shared cache for the rate limit.

### 8.3 Conclusion
MediFind shows that a simple web application can connect patients with nearby pharmacies and save
them unnecessary travel and phone calls. Pharmacies keep control of their own data, an administrator
keeps fake pharmacies out, and every result says how old it is. The project met its objectives:
search with distance and maps, requests answered once with partial availability, back-in-stock alerts,
a phone-friendly installable app, role-based security, and a large automated test suite. [TODO: your personal conclusion and what you learned.]

---

## References
[TODO: list only sources you actually used, in your university's style. Typical ones for this project:]
1. Django documentation, https://docs.djangoproject.com/
2. Leaflet documentation, https://leafletjs.com/
3. OpenStreetMap tile usage policy, https://operations.osmfoundation.org/policies/tiles/
4. Bootstrap documentation, https://getbootstrap.com/
5. Playwright for Python documentation, https://playwright.dev/python/

## Appendix
- A. How to run the project: `python scripts/setup.py` (Windows: `py scripts\setup.py`), then
  `runserver`; details in the project [README](../README.md).
- B. User guide: [USER_GUIDE.md](USER_GUIDE.md).
- C. Full test list: [TESTING.md](TESTING.md).
- C2. Online deployment (Render + Neon) and the online logins: [DEPLOYMENT.md](DEPLOYMENT.md).
- D. User test plan and results: [USER_TEST.md](USER_TEST.md).
- E. Technical details (database, roles, security): [ARCHITECTURE.md](ARCHITECTURE.md).
