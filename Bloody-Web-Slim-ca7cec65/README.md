# Bloody Web

A blood donation network built with Flask, SQLite/PostgreSQL, HTML, CSS and
JavaScript. The project is split into five folders, one per teammate. Put the
five folders together and you have the whole project, exactly as it runs today.

## النسخة المختصرة

اتضغط تنسيق الكود واتجمع الكود المتكرر، من غير ما تتشال أي صفحة أو ميزة.
ملفات قاعدة البيانات والبيانات الأصلية زي ما هي. تفاصيل العد والاختبار في `SLIM-NOTES.md`.

## باختصار

المشروع متقسّم خمس فولدرات، كل واحد لصاحبه:

| الفولدر | بتاع مين |
| --- | --- |
| `login/` | اللوجين والتسجيل والصفحة الرئيسية |
| `admin/` | صفحة الأدمن |
| `hospital/` | صفحة المستشفى |
| `donation_center/` | صفحة مركز التبرع |
| `data/` | الداتابيز والبيانات والشيمّا |

كل واحد يشتغل في الفولدر بتاعه بس. الملفات اللي بره الفولدرات (`app.py` و
`config.py` و `testkit.py` و فولدر `static/` و فولدر `tests/`) هي اللي بتجمع
الخمسة مع بعض، وبنغيّرها بالاتفاق بيننا.

للتشغيل: `pip install -r requirements.txt` وبعدين `python app.py`، وافتح
<http://127.0.0.1:5000>.

## The five parts

| Folder | Owner | What is inside | Pages and endpoints |
| --- | --- | --- | --- |
| `login/` | teammate 1 | the landing page, sign in, registration, password reset, and the guards the other parts import | `/`, `/api/login`, `/api/logout`, `/api/register`, `/api/session`, `/api/password-reset/*` |
| `admin/` | teammate 2 | the System_Admin console: organizations, pending accounts, all requests, donors | `/admin`, `/api/admin/dashboard`, `/api/admin/users/<id>/<action>` |
| `hospital/` | teammate 3 | the hospital desk: create and cancel requests, stock, profile | `/hospital`, `/api/hospital/requests`, `/api/hospital/stock`, `/api/hospital/profile` |
| `donation_center/` | teammate 4 | the donation centre desk: approve requests, stock, donors, profile | `/donation-center`, `/api/donation-center/requests`, `/api/donation-center/stock`, `/api/donation-center/donors`, `/api/donation-center/profile` |
| `data/` | teammate 5 | schema, seed rows, the bundled network dataset, the connection layer, migrations, the public organizations endpoint | `data/database/*.sql`, `data/db.py`, `data/init_db.py`, `/api/organizations` |

Every folder has the same shape, so once you know one you know all of them:

```
<part>/
├── __init__.py      the part's blueprint (how app.py picks it up)
├── routes.py        the pages and API endpoints this part owns
├── pages/           the HTML page itself
├── static/css|js/   the CSS and JavaScript for that page
├── tests/           this part's tests
└── README.md        what you own and the rules for changing it
```

## How the parts fit together

Five files and folders outside the parts do the connecting. They are shared, so
change them only when the whole team agrees:

| Shared thing | What it does |
| --- | --- |
| `app.py` | creates the Flask app, registers the five blueprints, serves `/vendor/*` and `/images/*`, runs `init_db()` at startup |
| `config.py` | the settings every part reads: database path, secret key, admin accounts, SMTP, session lifetime |
| `static/vendor/` | Bootstrap and Font Awesome, used by the admin, hospital and donation centre pages |
| `public/images/` | the two brand photos used by those pages |
| `testkit.py` | the shared test setup, so each part's tests get a fresh empty database |
| `tests/test_whole_project.py` | the merge check: every page with its assets, and one request from a hospital to a donation centre approving it |

Two things cross folder lines on purpose:

1. **Authentication.** `login/auth.py` holds `api_role`, `api_login_required`,
   `page_role`, `hash_password`, `verify_password` and `is_valid_phone`. The
   other four parts import their guards from there, so the answer to "who may
   call this" lives in one file instead of five.
2. **The database connection.** Every part opens a connection with
   `data.db.get_db()` and writes its own SQL against the schema in
   `data/database/`. That keeps `data` in charge of the tables and each part in
   charge of its own queries.

Nothing else is shared. A page's HTML, CSS and JavaScript live in that page's
folder, and no part imports code from another part except those two cases.

## Run the whole project

```bash
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. On a fresh database sign in as `admin` with
password `admin123`, or use one of the demo accounts listed below.

Demo accounts (development only):

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `admin123` | System_Admin |
| `system_admin` | `System@2026` | System_Admin |
| `blood_admin`, `network_admin`, `center_admin` | `Blood@2026`, `Network@2026`, `Center@2026` | Bank_Staff |
| `hospital_admin` | `Hospital@2026` | Hospital_Staff |

Change these before sharing a deployment. New accounts register from the
landing page and stay `Pending` until a System_Admin approves them.

## Run the tests

```bash
python -m unittest discover -s . -t . -v          # everything
python -m unittest login.tests.test_login -v      # only the login part
python -m unittest tests.test_whole_project -v    # only the merge check
```

Run the whole suite before you merge, and run your own part's tests while you
work. A part's tests are in its own `tests/` folder.

## Putting it on GitHub

1. Create one repository for the team (for example `bloody-web`).
2. Upload the five folders plus the shared files, so the repository root looks
   exactly like this folder.
3. Each teammate works on a branch named after their part
   (`login`, `admin`, `hospital`, `donation-center`, `data`) and only touches
   their own folder.
4. Merge order when you bring the work back together: `data` first (the tables
   everyone reads), then `login` (the guards everyone imports), then the three
   pages. If `data` changes a table, tell the team before you merge it.
5. After a merge, run `python -m unittest discover -s . -t . -v`. If the merge
   check passes, the project still starts and still works.

Keep `instance/` and `*.db` out of the repository: they are local databases and
`.gitignore` already excludes them.

## Page URLs

| Page | URL | Who can open it |
| --- | --- | --- |
| Landing page | `/` | everyone |
| Admin console | `/admin` | `System_Admin` |
| Hospital desk | `/hospital` | `Hospital_Staff` |
| Donation centre desk | `/donation-center` | `Bank_Staff` |

The old links (`/html/admin.html`, `/html/hospital.html`,
`/html/donation-center.html`, `/html/index.html`) still work: they redirect to
the URLs above.

## Deployment

Vercel detects the Flask application from `app.py` and `requirements.txt`.
Connect a Neon PostgreSQL database to the Vercel project using the Neon
Marketplace integration and select its free plan. The integration provides
`DATABASE_URL`, which the app requires for production on Vercel. Local
development continues to use SQLite.

Set these additional environment variables in the Vercel Production
environment:

- `APP_ENV=production`
- `BLOODNET_SECRET_KEY`: a random value of at least 32 characters
- `STAFF_PASSWORD`: a unique staff password

The legacy `admin` account is not created or renamed in Production. Use the
five explicit approved System_Admin accounts listed below. `ADMIN_USERNAME`
and `ADMIN_PASSWORD` are only used for local/development bootstrap and
Preview-style SQLite databases.

The additional `blood_admin`, `network_admin`, `center_admin`,
`hospital_admin`, and `system_admin` Production accounts are disabled unless
you set all five of these as unique Vercel Production Secrets:
`BLOOD_ADMIN_PASSWORD`, `NETWORK_ADMIN_PASSWORD`, `CENTER_ADMIN_PASSWORD`,
`HOSPITAL_ADMIN_PASSWORD`, and `SYSTEM_ADMIN_PASSWORD`. Use passwords of at
least 16 characters, then redeploy. These accounts are created as approved
`System_Admin` users, and password changes in the secrets are applied at
startup. Without all five secrets, no Production admin login is created. The
built-in demo passwords are for local development only.

To enable password recovery, add these environment variables to Vercel
Production and redeploy:

- `ADMIN_RECOVERY_EMAIL`: mailbox used for the system administrator's recovery
- `SMTP_HOST`, `SMTP_USERNAME`, and `SMTP_PASSWORD`: SMTP server credentials
- `SMTP_PORT`: usually `587` for STARTTLS or `465` for implicit TLS
- `SMTP_FROM`: optional sender address; defaults to `SMTP_USERNAME`

Keep SMTP credentials and recovery settings in Vercel Secrets, not in source
control. The reset flow emails a six-digit code that expires after 10 minutes,
allows up to five code attempts, and limits each account to three requests per
hour. Only a hash of each code is stored. Registered staff recover using their
account email; the configured recovery email is mapped to the system admin.
Password recovery returns an unavailable response until SMTP is configured.

Vercel Preview deployments intentionally use their own temporary SQLite
database, even if the Neon integration provides `DATABASE_URL` there. Preview
data is not persistent and cannot modify Production data. A new PostgreSQL
database starts with blood types and the bundled network dataset. Seed
transfers that require a `System_Admin` are deferred until the admin password
secrets above are configured. Existing SQLite records are not copied
automatically. Neon persists Production records across Vercel function
restarts, while its free compute may scale to zero when idle. After deployment,
verify that `/healthz` returns `{"ok": true}`.

## Where the data comes from

Local development loads the sample network from
`data/database/blood_bank_full.sql`. Production imports this bundled dataset
into PostgreSQL once, without replacing the existing system-admin account or
overwriting matching organizations, donors, or stock rows. Imported staff
accounts remain pending approval and use `STAFF_PASSWORD`. If a seed transfer
requires an unconfigured `System_Admin`, transfer import is deferred until the
admin secrets are set. This is a one-time seed import; it does not copy other
records from a local SQLite database. The app applies additive SQLite
migrations at startup.

The Egyptian institution records are sourced from the public Kaggle dataset
`ahmedelamir/blood-donor-distribution`. Donor identities and phone numbers are
not imported; only donation-center and hospital organization names are used.
