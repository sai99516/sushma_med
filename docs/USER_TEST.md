# User test (3–5 people)

A short test with real people, to show that MediFind works for its users and to find problems the
automatic tests cannot find. It takes about 15 minutes per person. Fill in the tables with what really
happened; do not invent results.

## 1. Before the test

- Use the online link https://medifind-tzh7.onrender.com (open it a minute early, the free service
  sleeps), or a laptop with a fresh demo database (`python scripts/setup.py --reset`). The online demo
  data, approvals included, is reset on every deploy (see [DEPLOYMENT.md](DEPLOYMENT.md#things-to-know-about-the-free-plan-and-the-demo-data)).
  The logins in the tasks (`customer1`, `clocktower_owner`) use `password123`, locally and online.
- Ask each person for consent: "I will note what you do and say, without your name, for my project report."
- Use a phone if possible (most users will use one).
- Do not help unless the person is stuck for more than 1 minute. Write down where they got stuck.

## 2. People

| ID | Age group | Phone or laptop | Uses medicine apps? | Language comfort (English) |
|---|---|---|---|---|
| U1 | [TODO] | [TODO] | [TODO] | [TODO] |
| U2 | [TODO] | [TODO] | [TODO] | [TODO] |
| U3 | [TODO] | [TODO] | [TODO] | [TODO] |
| U4 | [TODO] | [TODO] | [TODO] | [TODO] |
| U5 | [TODO] | [TODO] | [TODO] | [TODO] |

Try to include one older person (text size button) and one pharmacy owner or shop worker (tasks 6–7).

## 3. Tasks

| # | Task (read it to the person) | Success means |
|---|---|---|
| 1 | "Find a shop near Bapatla that has Dolo 650." | Opens a result with In Stock |
| 2 | "Which shop is nearest to you? How do you get there?" | Uses "Use my location", then Directions |
| 3 | "The shop has no Dolo 650. Is there another brand?" | Finds Calpol 650 under "other brands" |
| 4 | "Ask the shop to keep 2 strips for you." (log in as `customer1`) | Request sent |
| 5 | "Lantus is out of stock everywhere. Get a message when it is back." | Turns on the alert |
| 6 | "You are the shop owner (`clocktower_owner`). You sold one strip of Dolo 650." | Uses the −1 button |
| 7 | "Answer the customer's request." | Request answered |
| 8 | "Make the text bigger." | Uses the A+ button |
| 9 | "Install MediFind on your phone." (optional) | App icon on the home screen |

## 4. Results

Write ✔ (done alone), ◐ (done with a hint) or ✘ (not done), the time in minutes, and what the person said.

| Task | U1 | U2 | U3 | U4 | U5 | Notes / quotes |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |
| 6 | | | | | | |
| 7 | | | | | | |
| 8 | | | | | | |
| 9 | | | | | | |

## 5. Short questions after the test

1. How easy was MediFind to use? (1 = very hard, 5 = very easy)
2. Would you use it before going to a pharmacy? Why or why not?
3. What was confusing?
4. What is missing?

| Question | U1 | U2 | U3 | U4 | U5 |
|---|---|---|---|---|---|
| Ease (1–5) | | | | | |
| Would use it? | | | | | |
| Confusing | | | | | |
| Missing | | | | | |

## 6. Findings and changes

| # | Problem seen | How many people | Change made (or "future work") |
|---|---|---|---|
| 1 | [TODO] | | |

Summary for the report (Chapter 6): [TODO: 3–5 sentences, e.g. "4 of 5 people found a shop with the
medicine in under 2 minutes; 2 people did not see the Directions button at first, so …"].
