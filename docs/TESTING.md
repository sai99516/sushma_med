# Testing

How to run the tests, what they cover, and the latest results.

- **Unit/integration tests** (`tests/`, 273 tests in 21 files): Django's test client sends requests to
  the views and checks the responses and database rows. Each run uses a fresh test database.
- **Browser tests** (`e2e/`, 76 tests in 8 files): a real Chromium browser (driven by Playwright) clicks
  through the running app like a user.

## 1. Run them

```bash
python manage.py test tests                     # all 273 unit tests
python manage.py test tests.test_security       # one file

pip install -r requirements-dev.txt             # pytest, playwright, ruff
python -m playwright install chromium
python -m pytest e2e                            # all 76 browser tests
python -m ruff check .                          # lint (settings in ruff.toml)
python scripts/check_doc_links.py               # every link in the Markdown docs points to a real file
```

What `e2e/conftest.py` does:

- builds a **temporary database** (`migrate` + `seed_data`) and starts the app on port 8001 with
  `DEBUG=True`; `db.sqlite3` is never used;
- fails a test on any browser console error, page error, failed request or 4xx/5xx response, unless the
  test expects it (for example 404 for another user's data, or the failed request in the offline test);
- replaces OpenStreetMap tiles with a blank image, so tests do not load the public tile server;
- saves screenshots of failures in `e2e/screenshots/` (ignored by git).

`e2e/test_00_demo_script.py` runs first (by file name) because it approves the seeded pending pharmacy
"[DEMO] Patel Nagar Pharmacy" (owner `patelnagar_owner`).

GitHub Actions (`.github/workflows/ci.yml`) runs ruff, Django checks, the unit tests and the browser
tests on every push.

## 2. What the tests cover

### `tests/` (273)

| File | Tests | Covers |
|---|---|---|
| `test_improvements_customer.py` | 25 | Price (MRP), directions and WhatsApp links, other brands, opening hours and "Open now", back-in-stock alerts, suggestions and "did you mean", search log, prescription badge, Schedule X hidden, licence on the shop page, "we don't sell" note |
| `test_improvements_owner_admin.py` | 22 | Price on stock, quick stock buttons, CSV upload (all-or-nothing, size limit, sample file), searched-but-not-found card, hours without re-approval, licence checklist, CSV exports (no passwords, formula-safe), admin statistics, Schedule X refused |
| `test_improvements_shell.py` | 20 | Install manifest and icons, service worker (never caches HTML), offline page, text size button, privacy page, delete account |
| `test_manual_testing.py` | 19 | Referrer policy and OSM attribution, cancel reasons, partial availability, status texts, "All (N)" totals, owner notification read, migration count in the docs |
| `test_finishing.py` | 18 | Seed names, medicine-page distances, template tags, approval history and reason, stock delete cancels requests, customer-only requests, 404/500 pages |
| `test_features.py` | 17 | Registration, login, stock status, search, distance, requests, cancel, approval, catalogue, role checks, notifications |
| `test_admin_portal.py` | 16 | Admin dashboard, pharmacy list filters/search/pagination, approve/revoke, users, request monitor |
| `test_auth_profile.py` | 15 | Registration rules, login/logout, profile, password change/reset |
| `test_database_performance.py` | 15 | Query counts, unique constraint, indexes, cascades, pagination |
| `test_location_discovery.py` | 15 | Haversine, radius, distance sort, freshness |
| `test_pharmacy_dashboard.py` | 15 | Pharmacy dashboard, stock add/update/delete, answering requests, ownership |
| `test_discovery.py` | 14 | Medicine search and filters |
| `test_customer_dashboard.py` | 13 | Customer dashboard, my requests, notifications |
| `test_deployment_config.py` | 9 | Neon `DATABASE_URL` parsing with `sslmode=require` (URL wins), no database block in `render.yaml`, `build.sh` stops on Render without `DATABASE_URL` |
| `test_security.py` | 12 | Role access, isolation, POST-only actions, weak passwords, input limits |
| `test_regressions_pass3.py` | 8 | Rate limiter, proxy IP, limits, pincode, ids, page 0 |
| `test_regressions_fix_all.py` | 6 | Answered once, cancel vs answer, double approve, search order, duplicate request |
| `test_e2e_workflows.py` | 5 | Whole customer / pharmacy / admin journeys with the test client |
| `test_xss_map_popups.py` | 5 | Map popups do not run injected HTML |
| `test_demo_logins.py` | 2 | Demo logins shown only with DEBUG=True |
| `test_regressions_e2e.py` | 2 | Two bugs found in the browser (admin script, quantity input limits) |

### `e2e/` (76)

| File | Tests | Covers |
|---|---|---|
| `test_security.py` | 19 | Stored XSS payload on map and admin pages, 12 direct-URL role checks, cross-pharmacy 404s, GET logout 405 |
| `test_visitor.py` | 16 | Home, search filters and order, pagination, geolocation allowed/denied, maps, detail pages, layouts at 375px and 1280px |
| `test_auth.py` | 13 | Registration, login, lockout, Sign Out, password reset by console email, profile, change password |
| `test_pharmacy.py` | 10 | Dashboard and chart, stock add/set/delete, answer once, partial answer, re-approval after address change, revoked pharmacy |
| `test_admin.py` | 6 | Dashboard chart, approve with the checklist (double click, stale tab), revoke, catalogue, lists, Django admin |
| `test_improvements.py` | 6 | Quick stock buttons and back-in-stock alert, CSV upload all-or-nothing, phone layout (cards, folding filters), text size remembered, offline page and manifest, privacy page and delete account |
| `test_customer.py` | 5 | Request rules, tabs, cancel dialog, notifications |
| `test_00_demo_script.py` | 1 | The 5-minute demo from [MEDIFIND_PRESENTATION.md](../MEDIFIND_PRESENTATION.md) |

## 3. Test cases for the new features

The sample test cases T1–T11 (search, requests, security) are in the report,
[REPORT_DRAFT.md, section 6.2](REPORT_DRAFT.md#62-sample-test-cases). The new features add these:

| ID | Test case | Expected result | Covered by | Result |
|---|---|---|---|---|
| T12 | Stock has an MRP of Rs. 32.50 | "MRP ₹32.50" on search, medicine page and pharmacy page; no label when there is no price | `tests/test_improvements_customer.py::PriceTests::test_price_shown_everywhere`, `::test_no_price_no_label` | Pass |
| T13 | Open a shop with coordinates | "Directions" opens Google Maps with the shop's coordinates | `tests/test_improvements_customer.py::DirectionsAndWhatsAppTests::test_directions_links` | Pass |
| T14 | Shop with a 10-digit mobile number | WhatsApp link `wa.me/91…` with "Hi, is Dolo 650 available?"; no WhatsApp for a landline | `tests/test_improvements_customer.py::DirectionsAndWhatsAppTests::test_whatsapp_link_with_prefilled_text`, `::test_no_whatsapp_for_landline` | Pass |
| T15 | Medicine page of Dolo 650 | "Same medicine, other brands" lists Calpol 650 with the number of shops that have it; other strengths, archived and Schedule X brands are left out | `tests/test_improvements_customer.py::OtherBrandsTests::test_other_brand_listed_with_pharmacy_count`, `::test_excludes_other_strength_inactive_and_schedule_x` | Pass |
| T16 | Shop open 8 AM – 10 PM | Hours shown, "Open now" or "Closed now" badge; "Open 24 hours" when both times are equal | `tests/test_improvements_customer.py::OpenNowTests::test_hours_and_open_badge`, `::test_24_hours_and_no_hours` | Pass |
| T17 | Customer turns on an alert; stock goes from 0 to more than 0 | One notification "… is back in stock at … (pharmacy-reported)"; the alert is deleted; no second message | `tests/test_improvements_customer.py::StockAlertTests::test_restock_sends_notification_once`, `e2e/test_improvements.py::test_quick_stock_buttons_send_back_in_stock_alert` | Pass |
| T18 | Type "paracet"; search "paracetmol" | Suggestions Calpol 650 and Dolo 650; "Did you mean paracetamol?" | `tests/test_improvements_customer.py::SuggestionTests::test_suggest_endpoint`, `::test_did_you_mean` | Pass |
| T19 | Owner taps +1, Out of stock, −1 | 1 → 2, then 0 (Out of Stock); −1 never goes below 0 | `tests/test_improvements_owner_admin.py::OwnerFeatureTests::test_quick_buttons_plus_minus_out` | Pass |
| T20 | CSV file with one wrong row | Nothing is imported; the wrong rows are listed ("Row 3: …") | `tests/test_improvements_owner_admin.py::OwnerFeatureTests::test_csv_import_all_or_nothing`, `e2e/test_improvements.py::test_csv_upload_all_or_nothing` | Pass |
| T21 | Admin approves with only two of the three checks ticked | "Tick all checks before approving."; the pharmacy stays Pending | `tests/test_improvements_owner_admin.py::AdminFeatureTests::test_approve_needs_all_checks` | Pass |
| T22 | Admin downloads the users CSV; a name starts with "=" | No password column; the cell starts with `'` so it is not a formula | `tests/test_improvements_owner_admin.py::AdminFeatureTests::test_export_users_has_no_password_and_escapes_formulas` | Pass |
| T23 | Admin adds a Schedule X medicine | Refused: "Schedule X medicines cannot be listed on MediFind."; an existing Schedule X row is never public (404) | `tests/test_improvements_owner_admin.py::AdminFeatureTests::test_schedule_x_refused`, `tests/test_improvements_customer.py::PrescriptionAndScheduleXTests::test_schedule_x_hidden_from_public` | Pass |
| T24 | Schedule H medicine in stock | "Prescription needed" badge and note; no badge for OTC | `tests/test_improvements_customer.py::PrescriptionAndScheduleXTests::test_prescription_badge_and_note` | Pass |
| T25 | Customer opens "Delete my account" and types a wrong password | Nothing is deleted (GET also deletes nothing); with the right password the account and its data are deleted | `tests/test_improvements_shell.py::DeleteAccountTests::test_wrong_password_keeps_user`, `::test_get_shows_form_and_deletes_nothing`, `::test_right_password_deletes_user_and_data` | Pass |
| T26 | No internet, open a page | "You are offline" page with Retry; HTML pages are never cached | `e2e/test_improvements.py::test_offline_page_and_manifest`, `tests/test_improvements_shell.py::ServiceWorkerTests::test_content` | Pass |
| T27 | Phone screen (375px) | Tables become labelled cards, filters fold away, no sideways scrolling, buttons at least 40px high | `e2e/test_improvements.py::test_phone_layout_cards_and_folding_filters` | Pass |

## 4. Latest results (`main`, v2.1)

All 273 unit tests and all 76 browser tests passed on 2026-12-04 (`main`, v2.1); ruff, `manage.py check`, `makemigrations --check` and the doc link check were clean. One browser test (`test_search_reset_filters_and_no_results`) failed once because the Leaflet file could not be downloaded from the CDN (`unpkg.com`, network error) and passed on the re-run.

- Not covered in the browser: real email delivery, Firefox/Safari, the 10-per-hour request limit and the
  20-per-IP login limit (both covered by unit tests), installing the app on a real phone, and production
  settings. Real map tiles were checked by `scripts/take_screenshots.py`.

The history of every bug found and fixed is in [MEDIFIND_REVIEW.md](../MEDIFIND_REVIEW.md).
