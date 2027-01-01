# How MediFind works (user guide and rules)

What each kind of user can do in MediFind, and the rules the code enforces.
Checked against the code of version v3.2 (2026-12-31). Screenshots are in [screenshots/](screenshots/)
(made on 2026-12-31, version v3.2).
Try it online: https://medifind-tzh7.onrender.com (logins in [section 7](#7-demo-data)).

MediFind helps people find out which nearby pharmacy **reports** having a medicine.
Stock is typed in by the pharmacy itself ("pharmacy-reported"). The app does not check it,
it is not a reservation, and it is not medical advice. **MediFind does not sell medicines.** A banner at
the top of every page and the footer say so (`templates/base.html`): "MediFind does not sell medicines.
It shows pharmacy-reported stock, which is not a guaranteed reservation — call the pharmacy before you go."


## 1. The four kinds of user

| User | How the code knows | Lands on after login |
|---|---|---|
| Visitor | not logged in | – |
| Customer | `User.role == 'CUSTOMER'` | `/dashboard/customer/` |
| Pharmacy owner | `User.role == 'PHARMACY'` | `/dashboard/pharmacy/` |
| Admin | `User.role == 'ADMIN'` **or** `is_superuser` (`User.is_admin_user`, `accounts/models.py`) | `/dashboard/admin-portal/` |

`/dashboard/` sends each logged-in user to the right dashboard (`dashboard_dispatcher_view()`, `dashboard/views.py`).
Who may open which page is listed in [ARCHITECTURE.md](ARCHITECTURE.md#6-roles-and-permissions).

## 2. Visitor (anyone)

- **Home page** (`/`): counts of approved pharmacies, active medicines and in-stock listings at approved
  pharmacies, the 3 newest approved pharmacies, and a search box. Digits typed in the
  "City or Pincode" box are used as a pincode.
- **Maps** open on Bapatla (Andhra Pradesh) when the user has not shared a location
  (`MAP_DEFAULT_CENTER` in `config/settings.py`).
- **Medicine search** (`/medicines/search/`):
  - Text search matches medicine name, generic name, strength, dosage form, category, description
    and pharmacy name.
  - **Suggestions:** after 2 letters, the search box suggests up to 8 medicine names (brand or generic
    name). If a search finds nothing, the page shows "Did you mean …?" with up to 3 close spellings
  - Filters: category, dosage form, strength, city (part of the name), pincode (exact match),
    stock status, and **Open now only** (shops open at this moment in India time; shops without opening
    hours and shops "Closed today" are left out). On a phone the filters fold away behind a "Search & filters" button; "Use my location"
    stays visible.
  - With the browser's location (the user must allow it): a radius filter (1, 2, 5, 10 or 25 km, small
    distances for small towns) and "sort by distance".
  - **Order:** In Stock, then Low Stock, then Out of Stock; within each group, the most recently
    updated first (`STOCK_RANK`, `medicines/services.py`). With "sort by distance" the nearest comes first.
  - 10 results per page, with a list view and a map view.
  - Each result shows the pharmacy-reported stock, the **MRP** (if the pharmacy gave a price), a
    "Prescription needed" badge for Schedule H/H1 medicines (see below), the **Open now / Closed now /
    Closed today** badge, a **"Home delivery up to X km"** badge for shops that deliver, and a
    **Directions** button that opens Google Maps (only when the pharmacy has a map location).
  - Only **approved** pharmacies and **active** (not archived) medicines appear. **Schedule X**
    medicines are never listed (see below). **Expired stock** (a stock row whose expiry date has passed)
    is never shown anywhere public and cannot be requested.
  - Each search with words is saved once (first page only) for statistics as the search words, the town and the number of
    in-stock results. No user is stored with it.
- **Medicine detail** (`/medicines/<id>/`): every approved pharmacy that lists the medicine, in the same
  stock order, plus a map. "Use my location" adds the distance to each pharmacy and sorts nearest first
  ("Sort by stock" switches back). Opening a medicine from a search that used your location keeps it.
  Each pharmacy row shows the MRP, an "Open now" / "Closed now" badge (when the pharmacy gave its
  hours), and **Directions** and **WhatsApp** buttons. WhatsApp opens a chat with the pharmacy with the
  question "Hi, is <medicine> available?" already typed (only for a valid Indian mobile number).
  **Share on WhatsApp** sends a link to this medicine page to anyone (the link never contains your
  location).
- **Other brands:** the medicine page lists "Same medicine, other brands": other medicines with the same
  generic name and strength, with how many approved pharmacies report them in stock. Example in the demo
  data: Dolo 650 and Calpol 650 (both paracetamol 650mg).
- **Pharmacy directory** (`/pharmacies/`): search by pharmacy name or address, city, pincode,
  radius and **Open now only**. Sort by distance (needs location), name or newest. 9 per page, with a map.
- **Pharmacy detail** (`/pharmacies/<id>/`): address, phone (Call and WhatsApp buttons), Directions,
  **Share on WhatsApp**, the delivery badge, opening hours with an "Open now" / "Closed now" /
  "Closed today" badge, the **licence number**, map and stock list with
  MRP (20 per page). The licence number is shown to everyone on this page (it builds trust), but not in
  search results or the pharmacy directory. A pharmacy that is not approved is visible only to its owner
  and admins; anyone else is redirected to search with a message.
- **Privacy** (`/privacy/`, link in the footer): what MediFind stores, why, who sees it, and how to delete
  it, in plain words (India's DPDP Act 2023). The location used for a search is
  not stored; a home-delivery request saves the delivery location.

**Opening hours** (`pharmacies/models.py`): one opening and one closing time for every day. The same
time for both means "Open 24 hours"; a closing time earlier than the opening time means open overnight.
No hours given means no badge. "Open now" uses India time. The owner's **"Closed today"** switch
overrides the hours for the rest of that day (it stores today's date, so it switches itself off at
midnight).

### Prescription medicines (Schedule H, H1 and X)

Every medicine in the catalogue has a drug schedule (`Medicine.schedule`): OTC (no prescription),
Schedule H, Schedule H1 or Schedule X.

- For Schedule H/H1 medicines MediFind shows only pharmacy-reported availability and a "Prescription
  needed" badge — no advertising or promotional wording. The medicine page also says that the pharmacist
  will need the prescription.
- **Schedule X** (strong drugs with a high risk of misuse) is never listed. The catalogue form refuses
  it, and search, the medicine page (404), stock alerts and the stock upload skip it.

**Stock status** is set automatically when stock is saved (`Inventory.save()`, `inventory/models.py`):

| Quantity | Status |
|---|---|
| more than 10 | In Stock |
| 1 to 10 | Low Stock (1–10 units) |
| 0 | Out of Stock |

**Freshness** ("how old is this report?") uses one rule (`Inventory.freshness_tier`, `inventory/models.py`):

| Last update | Tier | Wording |
|---|---|---|
| up to 24 hours ago | FRESH | "Pharmacy-reported · updated within 24h" |
| 24 to 48 hours ago | MODERATE | "… updated 24–48h ago · confirm before visiting" |
| over 48 hours ago | STALE | "… updated over 48h ago · confirm before visiting" |

Search results show "Reported: <date> (X ago)". Anything older than 24 hours also gets a warning badge
"Reported >24h ago • Inquire to confirm". Times are shown in India time (`TIME_ZONE = 'Asia/Kolkata'`);
the database stores UTC.

## 3. Customer

- **Register** at `/accounts/register/customer/`. Username and email must be unique, ignoring
  upper/lower case. Password: at least 8 characters and Django's password validators (not too common,
  not all digits, not too similar to the username). Phone is optional; if given, 7–15 digits
  (`+`, spaces, dashes, dots and brackets allowed).
- **Log in / out.** After 5 wrong passwords for one username from one address, the login is blocked for up to
  15 minutes (all roles; Django admin uses the same login page). Sign Out is a button (a POST form) in the user menu.
- **Availability request** ("Is this medicine there?"): the "Request Availability" button on a search
  result opens `/requests/create/<pharmacy_id>/<medicine_id>/`. Rules (`create_availability_inquiry()`, `requests_app/services.py`;
  `requests_app/forms.py`):
  - the pharmacy must be approved and must list the medicine (any quantity);
  - only **customer** accounts can send requests (admins are redirected);
  - quantity 1 to 1000, optional note up to 1000 characters;
  - no second **pending** request for the same medicine at the same pharmacy;
  - at most 10 new requests per 60 minutes per customer;
  - the stock row must not be expired.
- **Home delivery** (only at shops that deliver): tick "Home delivery (cash on delivery)", tap
  **Use my location**, and give the address and a phone number (prefilled from the profile). The server
  checks that your location is inside the shop's delivery radius (straight line); outside it you can
  still ask and pick it up. The pharmacy delivers itself and you pay the delivery person in cash; MediFind
  does not sell or deliver anything. For prescription medicines the form says **"show the original
  prescription to the delivery person"**.
- **Prescription photo** (optional, any request): JPG or PNG, at most 8 MB. It is turned upright, made
  smaller (at most 1600 px) and saved again as a JPEG without its hidden data (camera, date, GPS). Only
  **you and that pharmacy's owner** can open it (admins cannot). It is stored in the database (the free
  host has no lasting disk). 30 days after the request is closed nobody can open it any more, and it is
  deleted.
- **Demo shops** show a warning next to the address and the photo: do not send a real prescription, address
  or phone number, because everybody can log in to a demo shop.
- **Request details** (`/requests/<id>/`, the "Details" link): the request, the answer, the delivery
  details and the photo. Only the customer and that pharmacy's owner can open it.
- **Favourite shops:** "Save to favourites" on a shop page; the customer dashboard lists them with the
  open and delivery badges. Tap again to remove.
- **Report wrong stock:** logged-in customers see "Report wrong stock" under each stock row (search,
  medicine page, shop page). Choose a reason (shop did not have it, wrong price, expired, something else)
  and an optional note. The admin sees the report; the owner gets a notification that says what was
  reported but not who reported it. One open report per customer per stock row per day.
- **My Requests** (`/requests/my-requests/`): tabs All Inquiries / Pending Review / Confirmed In Stock /
  Partially Available / Unavailable / Out for delivery / Delivered / Cancelled. Delivery requests have a
  "Home delivery" badge. A partial answer shows how many units the pharmacy has,
  for example "60 of 100 available". A cancelled request says why: "Cancelled by Customer",
  "Cancelled: pharmacy removed this medicine" or "Cancelled: pharmacy is no longer approved".
  The response column only says "Waiting for pharmacist review…" while the request is pending.
  A pending request can be cancelled (with a confirm dialog). Answered requests cannot be cancelled.
- **Back-in-stock alert:** when no approved pharmacy reports a medicine in stock, its page shows
  "Notify me when back in stock". When any approved pharmacy's stock for it goes from 0 to more than 0,
  the customer gets **one** in-app notification ("… is back in stock at <pharmacy>, <town>
  (pharmacy-reported)") and the alert is removed. "Cancel alert" turns it off. Visitors see
  "Log in to get an alert". There is no SMS or email.
- **Notifications** (`/accounts/notifications/`): unread count in the navbar bell, filters
  (all / unread / read), "Mark Read" for one, "Mark All as Read".
- **Profile** (`/accounts/profile/`), change password, and reset password by email.
  The reset works only where email is set up (locally the email is printed in the terminal). The online demo
  has no email, so the page says that password reset is not available and to contact the administrator.
- **Delete my account** (`/accounts/delete/`, from the profile page, customers only): the customer types
  the password again, then the account, its requests, stock alerts and notifications are deleted.
  Pharmacy owners and admins cannot do this themselves; they ask the admin.

### Request states

```
PENDING ──(pharmacy confirms)──────────> CONFIRMED     (final for pickup)
   │   ──(pharmacy has only some units)─> PARTIAL       (final for pickup, with available_quantity)
   │   ──(pharmacy declines)──────────> UNAVAILABLE   (final)
   │   ──(customer cancels)───────────> CANCELLED     (final, reason CUSTOMER)
   ├──(admin revokes the pharmacy)──> CANCELLED, reason PHARMACY_REVOKED, with an automatic note
   └──(pharmacy deletes that stock row)──> CANCELLED, reason STOCK_REMOVED, with an automatic note
```

Home-delivery requests go on, set by the pharmacy on the request's Details page:

```
CONFIRMED or PARTIAL ──(Mark out for delivery)──> OUT_FOR_DELIVERY ──(Mark delivered)──> DELIVERED (final)
```

Each step is a conditional update too (a double click cannot skip or repeat a step), only for delivery
requests, and the customer is notified each time.

`PARTIAL` ("Partially Available") needs an available quantity from 1 to the requested quantity minus 1,
so it is not offered in practice for a request of 1 unit (the form rejects it). The cancel reason is
stored in `cancel_reason`.

A request is **answered once**: only a PENDING request can change. The change is a conditional
database update (`... WHERE status='PENDING'`) inside a transaction, so a cancel and an answer at the
same moment cannot overwrite each other (`respond_to_availability_inquiry()`, `requests_app/services.py`).

## 4. Pharmacy owner

- **Register** at `/accounts/register/pharmacy/`: owner account plus pharmacy details in one step.
  One owner has exactly one pharmacy. Licence (registration) number must be unique. Pincode must be a
  6-digit Indian PIN that does not start with 0. Latitude (−90 to 90) and longitude (−180 to 180) are
  optional; without them the pharmacy has no map pin and no distance.
- A new pharmacy starts as **Pending** and is hidden from the public until an admin approves it.
  The owner can still log in and prepare stock.
- **Opening hours** are entered at registration and on the profile edit page (opens at / closes at;
  give both or neither).
- **Home delivery** (profile edit page): tick "We deliver to homes" and give a radius of 1 to 50 km.
  The shop needs a map location (the radius is measured from it). This does not need a new approval.
- **"Closed today"** (dashboard): one button marks the shop closed for the rest of today (badge
  "Closed today", left out of "Open now"); "Open again today" undoes it. Tomorrow the normal hours apply.
- **Inventory** (`/inventory/`): add a medicine from the active catalogue with a quantity and an
  optional **MRP** (₹, price per unit). If it is already listed, the new number **replaces** the old one
  ("Set quantity"). Optional per row: a **minimum stock** (the dashboard warns when the quantity is below
  it) and an **expiry date** (the earliest expiry on the shelf; one date per row). Expired rows are hidden
  from customers and marked "Expired … hidden from customers" in the owner's list; rows expiring within
  30 days are marked "Expires …". Edit the quantity, price, minimum and expiry, delete a row (a confirm page, then POST). Deleting a row
  cancels that medicine's pending requests at this pharmacy and notifies the customers. Search, filter by
  status and sort by last update, name or quantity.
- **Quick stock buttons:** each row has **−1**, **+1** and **Out of stock** buttons. One tap saves the
  new quantity (never below 0). Setting 0 does not cancel pending requests (only deleting a row does).
  Going from 0 to more than 0 sends the customers' back-in-stock alerts.
- **Upload stock file (CSV)** (`/inventory/upload/`): the header is
  `medicine_name,strength,quantity,price`. "Download a sample CSV" gives an example file. Each medicine
  must already be in the catalogue; quantity replaces the current quantity; price is optional (empty
  removes the shown price). The CSV does not change the minimum stock or expiry date. At most 1000 rows
  and 1 MB. It is **all-or-nothing**: if any row has a
  problem, nothing is imported and the page lists the problems by row number.
- **Request inbox** (`/requests/pharmacy-inbox/`, shows Pending by default; tabs Pending / Confirmed /
  Partial / Unavailable / Out for delivery / Delivered / Cancelled / All History): open a pending request
  (it shows the delivery address, phone, the customer's location in Google Maps and the prescription
  photo, if any) and choose one of three answers: "Confirm Medicine Available (pickup or delivery)", "Partially Available (only some units)" (then enter the units
  available, 1 to requested − 1) or "Report Medicine Unavailable / Out of Stock". Add a message (up to
  1000 characters). The customer is notified.
  After that the inbox shows "Answered" instead of "Respond". A cancelled request cannot be answered.
  Opening or answering a request marks the owner's "New availability request" notification for it as read.
  Answered delivery requests get a **Delivery** button: "Mark out for delivery", then "Mark delivered".
- **Dashboard** (`/dashboard/pharmacy/`): the "Closed today" switch, a **Stock checks** card (below your
  minimum; expired, hidden from customers; expiring in 30 days), stock counts, a doughnut chart,
  low/out-of-stock list,
  recent requests, and a **"Searched nearby but not found"** card: the top 10 searches in the last 30
  days, in the pharmacy's town (or with no town), that found nothing in stock with the
  search filters used (another pharmacy may have it). It helps the owner decide
  what to buy. Searches are anonymous.
- **Profile changes** (`/pharmacies/profile/edit/` or the profile page): if an **approved** pharmacy
  changes its name, address, city, pincode, latitude or longitude, it goes back to **Pending**, is hidden
  from search and the owner is notified (`apply_pharmacy_profile_update()`, `pharmacies/services.py`). Changing only the phone or state
  keeps it approved.
- A **revoked** pharmacy is hidden from the public and cannot add, edit or delete stock or answer requests.

## 5. Admin

- **Admin dashboard** (`/dashboard/admin-portal/`): user, pharmacy and request counts, the 5 newest
  pending pharmacies with "Review & approve" buttons, recent requests, and a bar chart of medicines per
  category.
- **Statistics** (on the admin dashboard): top 10 searched medicines in the last 30 days (with how many
  of those searches found nothing in stock with the filters used), **unanswered requests** (pending for more than 24 hours, the
  10 oldest listed) and **busy towns** (requests in the last 30 days per pharmacy town, top 5).
- **CSV downloads** (`/dashboard/admin-portal/export/<kind>.csv`, buttons on the dashboard and the
  pharmacy list): pharmacies, users and requests. Passwords are never exported. A cell that starts with
  `=`, `+`, `-` or `@` gets a `'` in front, so a spreadsheet does not run it as a formula.
- **Pharmacy approval** (`/pharmacies/manage/list/`, tabs All / Pending / Approved / Revoked). The number
  on "All (N)" is always the total of all pharmacies, whatever filter is open (same for "All Users (N)" and
  the request monitor's "All (N)").
  Approval has three states:

  ```
  PENDING ──Approve──> APPROVED ──Revoke──> REVOKED ──Approve──> APPROVED
     └──────Revoke (reject)──────────────────┘
  APPROVED ──owner edits name/address/location──> PENDING
  ```

  **Licence checklist:** before Approve the admin must tick three checks: "Licence number looks valid
  (format and state)", "Address and map location checked" and "Phone number called and owner confirmed".
  The server refuses the approval if any tick is missing. The checks are saved in the approval history.

  Approve and Revoke are separate buttons. Clicking one twice changes nothing the second time
  ("already approved"). Revoke has an optional **reason** (up to 500 characters) that is added to the
  owner's notification. Revoking cancels the pharmacy's pending requests and notifies those customers and
  the owner (`set_pharmacy_approval()`, `pharmacies/services.py`).
- **Approval history:** every status change (approve, revoke, and "back to Pending" after an owner edit)
  is stored with who, when, the old and new status and the reason. The owner and admins see it on the
  pharmacy page; it is also read-only in Django admin.
- **Medicine catalogue** (`/medicines/manage/`): add and edit medicines, including the drug schedule
  (OTC, H or H1; Schedule X is refused). Name + strength + dosage form must be unique (ignoring case). Medicines are **archived** (untick "Active"), not deleted; archived
  medicines disappear from search, the detail page, the add-stock form and new requests.
- **Users** (`/pharmacies/manage/users/`, customers and pharmacy owners) and **all requests**
  (`/pharmacies/manage/requests/`, filters All / Pending / Confirmed / Partially Available / Unavailable /
  Out for delivery / Delivered / Cancelled) with search. Cancelled rows show the cancel reason; partial
  rows show "X of Y available". The admin does **not** see delivery addresses, delivery phones or
  prescription photos (not in the portal and not in Django admin).
- **Wrong-stock reports** (`/inventory/reports/`, "Stock Reports (N)" button on the dashboard): open
  reports first, with the medicine, shop, reason, note, what is shown now and who reported it.
  "Mark checked" closes a report.
- **Django admin** (`/admin/`): needs `is_staff`; you log in on the normal login page. Prescription photos are not registered there, and the
  delivery address, phone and location are hidden on the request page. Approval fields are read-only there; the
  "Approve/Revoke selected" actions use the same service as the portal, so notifications still go out.

## 6. Notifications sent by the app

| Event | Who is notified |
|---|---|
| Customer registers | the customer (welcome) |
| Pharmacy registers | the owner ("pending admin verification") |
| Pharmacy approved / revoked | the owner |
| Approved pharmacy edits name, address or location | the owner (needs re-approval) |
| New availability request | the pharmacy owner (marked read when the owner opens or answers that request) |
| Request confirmed / partially available / unavailable | the customer |
| Pharmacy revoked while requests are pending | each affected customer |
| Pharmacy deletes a stock row with pending requests | each affected customer |
| Medicine back in stock (0 → more than 0 at an approved pharmacy, not expired) | each customer with an alert for it (once; the alert is then removed) |
| New home-delivery request | the pharmacy owner ("New home-delivery request …") |
| Delivery request out for delivery / delivered | the customer |
| A customer reports wrong stock | the pharmacy owner (what was reported, not who) |

Notifications are in-app only. There are no emails or SMS for these events; email is used only for
password reset.

## 7. Demo data

`python manage.py seed_data` creates the demo data. It runs only when `DEBUG=True` (local), or on the
online demo when `DEMO_SEED=True` and `DEMO_ADMIN_PASSWORD` (12+ characters) are set
([DEPLOYMENT.md](DEPLOYMENT.md#2-deploy-to-render-web-app--neon-database)). It creates:

- **22 made-up pharmacies** marked "[DEMO]" on real streets (OpenStreetMap) across Bapatla district,
  Andhra Pradesh, with real PIN codes (Suryalanka uses Bapatla's 522101, because OpenStreetMap has none
  for it). 20 are approved, 2 are pending for the approval demo. Big shops list 50–60 medicines,
  village shops only about 10 basics:

  | Pharmacy | Town | Hours | Size | Owner login |
  |---|---|---|---|---|
  | [DEMO] Clock Tower Medicals | Bapatla | 8:00 AM – 10:00 PM | big | `clocktower_owner` |
  | [DEMO] Sri Lakshmi Medical Hall | Bapatla | Open 24 hours | medium | `srilakshmi_owner` |
  | [DEMO] Bus Stand Medicals | Bapatla | 6:00 AM – 11:00 PM | medium | `busstand_owner` |
  | [DEMO] Srinivasa Nagar Pharmacy | Bapatla | 9:00 AM – 9:00 PM | medium | `srinivasanagar_owner` |
  | [DEMO] College Road Medical Hall | Bapatla | 8:00 AM – 8:30 PM | medium | `collegeroad_owner` |
  | [DEMO] Venkateswara Medical Stores | Chirala | 7:30 AM – 9:30 PM | medium | `venkateswara_owner` |
  | [DEMO] Church Road Chemists | Chirala | 9:00 AM – 9:00 PM | medium | `churchroad_owner` |
  | [DEMO] Kothapeta Medicals | Chirala | Open 24 hours | big | `kothapeta_owner` |
  | [DEMO] Vetapalem Market Medicals | Vetapalem | 8:00 AM – 9:00 PM | medium | `vetapalemmarket_owner` |
  | [DEMO] Sai Ram Medical Stores | Vetapalem | 7:00 AM – 1:00 PM (closes early) | small | `sairam_owner` |
  | [DEMO] Karlapalem Village Medicals | Karlapalem | 8:00 AM – 8:00 PM | small | `karlapalem_owner` |
  | [DEMO] Ponnur Health Pharmacy | Ponnur | 8:30 AM – 11:00 PM | medium | `ponnurhealth_owner` |
  | [DEMO] Itikampadu Road Medicals | Ponnur | 11:00 AM – 10:00 PM (opens late) | medium | `itikampadu_owner` |
  | [DEMO] Repalle Town Pharmacy | Repalle | 8:00 AM – 10:30 PM | big | `repalletown_owner` |
  | [DEMO] Azad Street Medicals | Repalle | 9:00 AM – 7:00 PM | medium | `azadstreet_owner` |
  | [DEMO] Harbour Road Medicals | Nizampatnam | 7:00 AM – 7:00 PM | small | `harbourroad_owner` |
  | [DEMO] Beach Road First Aid Pharmacy | Suryalanka | 10:00 AM – 6:00 PM | small | `beachroad_owner` |
  | [DEMO] Pittalavanipalem Medicals | Pittalavanipalem | 8:00 AM – 8:00 PM | small | `pittalavanipalem_owner` |
  | [DEMO] Parchur Main Road Pharmacy | Parchur | 8:00 AM – 9:00 PM | medium | `parchurmain_owner` |
  | [DEMO] Annapurna Medical Hall | Parchur | Open 24 hours | medium | `annapurna_owner` |
  | [DEMO] Patel Nagar Pharmacy (**pending**) | Bapatla | 9:00 AM – 9:00 PM | – | `patelnagar_owner` |
  | [DEMO] Maya Bazar Pharmacy (**pending**) | Repalle | 9:00 AM – 9:00 PM | – | `mayabazar_owner` |

- **81 medicines** with a drug schedule (OTC, H or H1; never X): fever and pain, antibiotics, diabetes,
  BP and heart, stomach, allergy, cough and cold, vitamins, skin, ORS and first aid, women's health and
  children's syrups and drops. Many generics have several brands (for example Dolo 650, Calpol 650 and
  Pacimol 650; Glycomet 500 and Glyciphage 500; Candid and Clocip cream), so "other brands" has
  something to show.
- **613 stock rows** with an example MRP: about 72% In Stock, 18% Low Stock and 11% Out of Stock. The
  stock of most shops is picked by a fixed random seed, so every run makes the same data. Some rows are
  backdated (30 hours to 4 days) to show the freshness badges. Demo stories:
  - **Lantus Solostar is out of stock everywhere** (try the back-in-stock alert, then add stock as an
    owner);
  - some medicines are in only one or two shops, so distance matters: Levoflox 500 (Repalle), Vertin
    16 (Ponnur), Clopilet 75 (Chirala), Permite Cream (Chirala), Istavel 100 (Bapatla, Repalle),
    Regestrone 5mg (Bapatla, Parchur);
  - ORS is in stock in every town.
- **10 requests** in five states (pending, confirmed, partially available, unavailable, cancelled), a
  few notifications, and **30 example searches** (for example "lantus", "thyronorm" and "vertin" with
  nothing found nearby), so the "Searched nearby but not found" card and the admin statistics have
  something to show.
- These logins:

26 users in all (1 admin, 3 customers, 22 owners):

| Role | Username | Local password | Online (https://medifind-tzh7.onrender.com) |
|---|---|---|---|
| Admin (superuser) | `admin` | `admin123` | private: the `DEMO_ADMIN_PASSWORD` set in the Render dashboard (not in the repository) |
| Customers (Ravi Teja, Lakshmi Prasanna, Srinivasa Rao) | `customer1`, `customer2`, `customer3` | `password123` | `password123` |
| Approved owners (20) | `clocktower_owner`, `srilakshmi_owner`, `busstand_owner`, `srinivasanagar_owner`, `collegeroad_owner`, `venkateswara_owner`, `churchroad_owner`, `kothapeta_owner`, `vetapalemmarket_owner`, `sairam_owner`, `karlapalem_owner`, `ponnurhealth_owner`, `itikampadu_owner`, `repalletown_owner`, `azadstreet_owner`, `harbourroad_owner`, `beachroad_owner`, `pittalavanipalem_owner`, `parchurmain_owner`, `annapurna_owner` | `password123` | `password123` |
| Pending owners (2) | `patelnagar_owner`, `mayabazar_owner` | `password123` | `password123` |

The login page, home page and footer show these logins only when `DEBUG=True`, so the online site does
not list them. Everyone who has the link can use the `password123` logins online: never enter real data
there.

**v3 demo fields** (`medicines/demo_extras.py`, filled by `seed_data`): 12 of
the 20 approved shops deliver (3 to 8 km; village shops do not); every stock row has an expiry date
(about 3% expired and hidden, about 8% expiring within 30 days, the rest 3 to 24 months away); a bit
more than a third of the rows have a minimum stock. **Clock Tower Medicals** (`clocktower_owner`) always has 1 expired row,
2 rows expiring soon and 2 rows below the minimum, for the dashboard demo. Medicines used in the demo
stories (Dolo 650, Lantus, Levoflox 500, Vertin 16, …) never get an expired date. The dates are relative
to the day `seed_data` last ran, so they are fresh again after every run.

Running `seed_data` again (online: every deploy) makes no duplicates. It gives the demo accounts, demo shops
(name, hours, approval state: Patel Nagar and Maya Bazar are pending again), demo stock, example requests
and searches their original values with recent dates. Changes made to demo shops are lost; real shops, users,
requests and searches are never changed. Details: [DEPLOYMENT.md](DEPLOYMENT.md#things-to-know-about-the-free-plan-and-the-demo-data).

"Open now" uses India time (`TIME_ZONE = 'Asia/Kolkata'`). Each shop has one opening time for every
day; closed days (for example Sunday) cannot be set.

## 8. Using MediFind on a phone

- **Phone layout:** tables turn into cards, the search filters fold away, and buttons are bigger (about
  44 pixels tall) so they are easy to tap.
- **Install as an app:** the browser offers "Install" or "Add to Home screen" (web app manifest). MediFind
  then opens full screen with its own icon. The **Android app (APK)** is published in release v3.1; it is
  the same site, packed with PWABuilder (a Trusted Web Activity, no browser bar): see [ANDROID_APK.md](ANDROID_APK.md).
- **Weak internet:** a service worker saves the CSS, JavaScript and icons, so pages load faster. If a page
  cannot load, a simple offline page is shown. Pages themselves are **never** saved, so private data and
  old stock are never shown from the phone's memory.
- **Bigger text:** the **A+** button in the top bar makes all text larger (for older users). The choice is
  remembered on that device.
- Charts (Chart.js) load only on the dashboards, so other pages are lighter.

## 9. What MediFind does not do

No online payments (delivery is cash on delivery, by the pharmacy itself), no reservations, no
delivery tracking; no medicine reminders; no automatic stock sync
with pharmacy billing software; no SMS or email alerts (in-app only); no Telugu pages yet; no road
distance (distance and the delivery radius are straight lines); the Android app is the website in a
Trusted Web Activity, not a native app.
