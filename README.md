# Digital Lost and Found Management System

A web application for educational institutions to report, match, verify and return lost items, with a full audit trail.

Built with Python 3.11+, Django 5.2 and PostgreSQL (SQLite works for local development).

## Student interface

- Every found item is shown as a lost-property tag, so students can scan what's been handed in at a glance.
- A five-step journey bar (Reported, Possible match, Claim checked, Ready to collect, Back with you) on every lost report and claim tells students where they are and what happens next.
- Report forms are split into short steps with a review screen before sending.
- Each page has a "how this works" panel, and new students get a three-slide welcome tour (replayable from the guide page).
- Works offline: fonts and icons are bundled, so no internet is needed for a demo.
- Mobile-first, with a bottom tab bar on phones.

## Staff desk

Security officers and administrators get a Staff desk link with its own navigation:

- **Overview:** claims to check, items ready for collection, what's on the shelf, a daily routine checklist that ticks itself off, and recent activity.
- **Claims:** a queue, oldest first, with claims waiting over three days flagged in red.
- **Check a claim:** the claimant's answers side by side with the finder's private detail, plus warning signs (match score with their lost report, competing claims, earlier rejected claims, reviewing an item you logged yourself). Rejecting requires a note.
- **Release:** the claimant's name to check against their ID, a large code box, and the number of attempts left.
- **On the shelf:** every item in custody with days left in its holding period.
- **Lost reports:** what students are looking for, with the best match on the shelf.
- **Reports, holding period and audit log** for administrators.

## Run it locally

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo --users
python manage.py runserver
```

Open http://127.0.0.1:8000 and log in with any demo account. Every demo password is `DemoPass2026!`.

| Username | Role | What to try |
| --- | --- | --- |
| `student` | Student | Has a lost phone report with a match waiting. Open it and claim the found item. |
| `finder` | Student | Handed in the found phone. |
| `security` | Security officer | Review the claim, then release the item using the code. |
| `admin` | Administrator | Audit log, reports, holding period, user and category settings. |

In development, emails (including collection codes) are printed in the terminal running `runserver`.

## The main flow

1. An owner reports a lost item. A finder or security officer logs a found item, including a **private detail** that is never shown publicly.
2. The system scores possible matches (category, location, date and fuzzy text similarity) and emails owners when a similar item is handed in.
3. The owner submits a claim, answering questions about the item.
4. A security officer compares the answers with the private detail and approves or rejects the claim.
5. On approval, the owner gets a one-time **collection code**. Only a hash of it is stored. Five wrong attempts lock it.
6. Security enters the code at handover. The item is marked returned and every step is in the audit log.
7. Found items unclaimed after the holding period (60 days by default) are flagged so an admin can record them as donated or disposed.

## Useful commands

```bash
python manage.py test                  # run the 24 automated tests
python manage.py process_holding       # flag items past their holding period (run daily via cron)
python manage.py createsuperuser       # create your own admin account
```

## Using PostgreSQL

Create a database, then set the variables from `.env.example` in your shell before running `migrate`:

```bash
export DB_NAME=lostfound DB_USER=postgres DB_PASSWORD=yourpassword
python manage.py migrate
```

## Security features (OWASP Top 10:2025)

- Role-based access control on every management page; staff cannot review their own claims.
- Collection codes stored as HMAC-SHA256 hashes, time-limited and locked after 5 failed attempts.
- Append-only audit log: entries cannot be edited or deleted, even from the admin panel.
- CSRF protection, Django ORM (no raw SQL), 10-character minimum passwords, 5 MB upload limit.
- Secure cookies, HSTS and HTTPS redirect when `DJANGO_DEBUG=false`.
- Optional restriction of sign-ups to institutional email domains (`ALLOWED_EMAIL_DOMAINS`).

## Project layout

```
accounts/   users, roles, registration and login
items/      models, matching, claims, audit log, views, tests, management commands
templates/  pages (Bootstrap 5)
config/     settings and URLs
```
