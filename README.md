# NCL Clearance

_Working name. See "Rebranding the platform" below._

An operations platform for clearing and forwarding agencies at the Nimule border.
It keeps truck records, border charges, documents and cash in one place, and each
agency only ever sees its own records.

Owned by National Carrier Logistics Ltd. Built by Junub Webbers.

## Where we are

The platform is built in phases. Phase 1 is done.

| Phase | What it covers | Status |
| --- | --- | --- |
| 1. Foundation | Company sign-up and approval, sign in, roles, staff invitations, company details and logo | Done |
| 2. Business Book | One record per clearance operation, charges in SSP and USD, payments, balances, reports | Next |
| 3. Documents and bonds | Documents per truck, phone photos and scans, bonds register | Planned |
| 4. Money | Cash ledger with daily closing, bank accounts, field ledger | Planned |
| 5. Manager tools | Dashboard figures, announcements, staff debt and leave requests | Planned |
| 6. Customer portal | Consignment owners follow their trucks and upload documents | Planned |
| 7. Pilot and billing | National Carrier Logistics runs real trucks on it, then other agencies join and pay the monthly fee | Planned |

## Monthly fee

Each agency pays **$20 a month**, one fee for the whole agency however many
staff it has. National Carrier Logistics' own workspace is free.

Agencies pay by bank transfer or mobile money, so the platform does not charge
anyone automatically. The platform admin handles it by hand in `/admin/`:

- **Fee not paid**: tick the agency and choose "Pause access". Its staff are locked
  out, its managers get an email, and its records stay safe.
- **Fee paid**: tick the agency and choose "Approve, or restore access after payment".
  Its managers get an email and everything is as they left it.

Phase 7 adds a record of each payment, a "paid until" date per agency, and a list
of who is overdue, so the admin knows whom to pause without keeping track on paper.

## Who uses it

- **Platform admin** (us): approves new companies and name changes, and pauses or
  restores agencies when the monthly fee is late or paid, at `/admin/`.
- **Manager**: runs their company's workspace, invites staff and sets roles.
- **Field officer**: will record truck operations and documents at the border.
- **Finance officer**: will handle cash, bank accounts and payments.

## Run it on your laptop

You need Python 3.12 or newer.

```bash
# 1. Get the code and go into the folder
git clone https://github.com/mathiang-mathew/ncl-clearance-platform.git
cd ncl-clearance-platform

# 2. Make the project's own toolbox and switch it on
python3 -m venv .venv
source .venv/bin/activate

# 3. Install the packages
pip install -r requirements.txt

# 4. Make your own settings file
cp .env.example .env
```

Open `.env` and set `DEBUG=True`. Leave `DATABASE_URL` empty to use a simple SQLite file on your laptop.

```bash
# 5. Build the database tables
python manage.py migrate

# 6. Make yourself the platform admin
python manage.py createsuperuser

# 7. Start the server
python manage.py runserver
```

Then open http://localhost:8000.

### Try the whole flow

1. Go to http://localhost:8000/register/ and register a company. You land on the "waiting for approval" page.
2. In another browser (or a private window), sign in at http://localhost:8000/admin/ as the platform admin.
3. Open **Companies**, tick the new company, choose **Approve selected companies** and press **Go**.
4. Back in the first browser, refresh. The workspace opens.
5. Open **Staff** and invite someone. On your laptop the email prints in the terminal where `runserver` is running. Copy the link from there, or from the box on the Staff page, and open it in a private window to join as that person.

## Run the tests

```bash
python manage.py test
```

The tests cover signing up, approval, invitations (used, expired, replaced and cancelled links), roles, and checks that one company can never reach another company's staff or invitations.

## How the code is organised

```
config/          Settings and the main list of web addresses
accounts/        Companies, users, roles, invitations and their pages
  models.py        What we store: Company, User, Invitation
  forms.py         The forms people fill in, with their checks
  views.py         What happens when someone opens a page or presses a button
  decorators.py    Guards: signed in, approved company, managers only
  emails.py        The wording of every email we send
  admin.py         The platform admin screens
  tests.py         Automatic checks for all of the above
workspace/       The first page after signing in
templates/       The HTML for every page
static/          CSS, JavaScript, fonts and icons
```

## Keeping companies apart

Every record belongs to a company. Pages always look records up through the signed-in
person's own company, for example:

```python
invite = get_object_or_404(Invitation, pk=pk, company=request.user.company)
```

If someone types the number of another company's record into the address bar, they get
"page not found". Every new feature must follow the same pattern.

## Rebranding the platform

The platform's name, logo and colours are kept in three places, so a new brand
does not mean editing pages one by one:

1. **Name, plate word and owner**: `PLATFORM_NAME`, `PLATFORM_PLATE` and `PLATFORM_OWNER`
   in `config/settings.py`, or set them in `.env`.
2. **Logo and icons**: replace the four files in `static/img/brand/` and keep the same file names:
   - `logo.png`, the full colour logo
   - `logo-white.png`, the version for dark backgrounds
   - `favicon.png`, 32 by 32 pixels, for the browser tab
   - `icon-180.png`, 180 by 180 pixels, for phone home screens
3. **Colours**: the six values in `static/css/brand.css`. The workspace and the admin both read them.

Each company's own logo (uploaded on its Company page) is separate from the platform logo.

## Putting it on a server (later)

When we deploy, the server needs:

- PostgreSQL, with `DATABASE_URL` in `.env` pointing to it
- `DEBUG=False`, a long random `SECRET_KEY`, and the real domain in `ALLOWED_HOSTS`
- Email settings (`EMAIL_HOST` and the rest), so invitations and password links are really sent
- Gunicorn to run Django, with Nginx in front serving `/static/` and `/media/`
- `python manage.py collectstatic` after every update

## Credits

- Logo and colours: National Carrier Logistics Ltd (`static/img/brand/`, `static/css/brand.css`)
- Fonts: Barlow by Jeremy Tribby, SIL Open Font License (`static/fonts/OFL-LICENSE.txt`)
- Icons: Material Symbols by Google, Apache License 2.0 (`static/icons/LICENSE.txt`)
