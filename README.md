# NCL Clearance

_Working name. See "Rebranding the platform" below._

An operations platform for clearing and forwarding agencies at the Nimule border.
It keeps truck records, border charges, documents and cash in one place, and each
agency only ever sees its own records.

Owned by National Carrier Logistics Ltd. Built by Junub Webbers.

## Where we are

The platform is built in phases. It works like NimOps, which National Carrier Logistics
asked us to match: the Business Book, its charges and the Bonds Registry follow the NimOps
forms field for field.

| Phase | What it covers | Status |
| --- | --- | --- |
| 1. Foundation | Company sign-up and approval, sign in, roles, staff invitations, company details and logo | Done |
| 2. Business Book | Operations with NimOps' charges, dated entries, consignee payments, balances, statements, edit as grid, download for Excel | Done |
| 3. Documents and bonds | Bonds Registry. Documents per truck, with phone photos and scans | Done |
| 4. Money | Cash book with a daily cash count, bank accounts, field ledger | Done |
| 5. Manager tools | Announcements, leave requests, staff debts, cash and operations figures | Done |
| 6. Customer portal | Consignment owners follow their trucks and upload documents | Planned |
| 7. Pilot and billing | Monthly fee and receipts (done). Server, domain, training, then real trucks and other agencies | Started |

## Monthly fee

Each agency pays **$20 a month**, one fee for the whole agency however many
staff it has. National Carrier Logistics' own workspace is free.

Agencies pay by bank transfer or mobile money, so the platform does not charge
anyone automatically. The platform admin handles it in `/admin/`:

1. **A new agency is approved.** It gets free days (30 unless `FREE_DAYS_FOR_NEW_AGENCIES`
   says otherwise). Its "paid until" date is the last free day.
2. **The agency pays.** Open **Payments**, press **Add payment**, pick the agency and fill in
   the amount, months and reference. Its "paid until" date moves forward and its managers
   get an emailed receipt. Managers see all their receipts on the **Monthly fee** page.
3. **Reminders.** `python manage.py send_fee_reminders` emails agencies 3 days before the fee
   is due and on the first day it is late. On the server it will run every morning.
4. **The fee is late.** Agencies keep access for 7 grace days. In **Companies**, the
   **By monthly fee** filter shows who is late and who is ready to pause.
5. **Pausing.** Tick the agency and choose "Pause access". Its staff are locked out, its
   managers get an email, and its records stay safe.
6. **Restoring.** Once paid, tick it and choose "Approve, or restore access after payment".

A late payment counts from the day it is paid, so an agency never pays for days after
its fee ran out. To show agencies how to pay (your bank account or mobile money number),
set `FEE_PAYMENT_DETAILS` in `.env`.

## Who uses it

- **Platform admin** (us): approves new companies and name changes, and pauses or
  restores agencies when the monthly fee is late or paid, at `/admin/`.
- **Manager**: runs their company's workspace, invites staff, posts announcements and
  decides on leave and debt requests.
- **Field officer**: records operations and bonds, uploads truck documents, adds customers,
  records what they spend at the border, and asks for leave and debts.
- **Finance officer**: keeps the charge list, records consignee payments, the cash book and
  the bank accounts, and gives field officers money for the border.

Everyone sees the Business Book, the bonds, the customers and the charge list. Only managers
and finance officers see the cash book, the bank accounts and cash figures. Only managers
and field officers see the truck documents, as in NimOps.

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
3. Open **Companies**, tick the new company, choose **Approve, or restore access after payment** and press **Go**.
4. Back in the first browser, refresh. The workspace opens.
5. Open **Staff** and invite someone. On your laptop the email prints in the terminal where `runserver` is running. Copy the link from there, or from the box on the Staff page, and open it in a private window to join as that person.

## Run the tests

```bash
python manage.py test
```

The tests cover signing up, approval, invitations, roles, pausing and restoring access,
the monthly fee (paid until dates, receipts, reminders), announcements, leave and debt
requests, sign in limits (five wrong passwords lock an email for 15 minutes), customers and charges, the Business Book (references, needed charges, dated
entries, payments, statements, edit as grid), the Bonds Registry, truck documents (file
checks, privacy, removing files), the cash book, daily closing, bank
accounts and the field ledger, and checks that one company can never reach another
company's records.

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
billing/         The monthly fee: payments, paid until dates, reminders
  fees.py          The fee rules in one place
book/            The Business Book, bonds, customers and the charge list
  operations.py    The Business Book rules: references, totals, payments, standard charges
  grid.py          Edit as grid: many operations changed at once
documents/       Truck documents: scans and photos, kept private
  storage.py       Saves document files in the private folder, outside the web's reach
team/            Announcements, leave requests and staff debts
money/           Cash book, daily cash count, bank accounts, field ledger
  cash.py          The cash book rules: balances, closing and locking days
  bank.py          Bank entries, and their cash book side when cash moves
  field.py         What each field officer is holding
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

## How the money pages fit together

Everything is kept in SSP and USD side by side. The platform never converts one into the
other, because the rate changes and agencies pay and receive both.

- **Cash book**: money in and out of the office cash box, day by day. At the end of the day
  someone counts the box and closes the day. If the count is different from the book, the
  difference is recorded so the book matches the box. A closed day, and every day before it,
  is locked. Only a manager can open the latest closed day again.
- **Bank accounts**: deposits and withdrawals for each account. Tick "This is office cash"
  when cash goes from the office to the bank (or back), and the cash book is updated too.
- **Field ledger**: money given to field officers from the cash box, what they spend at the
  border, and what they hand back. Money given or handed back updates the cash book too.

First time using the cash book? Add what is in the box as Money in, with the kind
"Opening balance". Bank accounts take their opening balance when you add them.

## How the Business Book works

It follows NimOps, so people moving from NimOps find the same fields.

- **An operation** is one clearance: date, truck number, container no., consignee, type of
  goods, facilitator, comment and status (In progress, Released, On hold). It gets a
  reference like `NCL-2026-000012`. A truck can have several operations.
- **Charges** come from the charge list, which can start from the standard Nimule charges
  in one click (Charges page). "Once per truck" charges, like Arrival, Tariff and Jebel
  Customs, get a box on every operation. Needed ones must be filled in, with 0 if there is
  no charge, before the record shows as complete. Dated entries, like E-permit, Agent Fee or
  an Adjustment, are added on the operation's page with their own date and remarks.
- **Payments** from the consignee go into the cash book (cash) or a bank account, and can only
  be removed from the operation, so the book and the money always match.
- **Spending at the border** in the field ledger can be linked to an operation.
- **Statements**: every customer has a printable statement of all their operations, charges,
  payments and what they still owe.
- **Edit as grid**: like NimOps' grid. The operations in the current filter sit in one table
  with a box for every detail and every "once per truck" charge, then the charges total, the
  record status (complete, or how many needed charges are missing), the comment and the status.
  Each row saves on its own and shows Saved once it is stored. "Add row" adds a new operation,
  and rows copied from Excel can be pasted in (dates day first, like 4/12/2026). Arrows, Tab and
  Enter move, Escape undoes a box and Ctrl+Enter saves the row. If someone else saved a truck
  after the grid was opened, the grid says so instead of overwriting their work.
- **Bonds Registry**: date, truck, container no., consignee, goods, packages, CVET declaration,
  CUDA/CUDABO and a comment. A bond is a draft until every field but the comment is filled in.

## How documents work

- **A document** is one paper for one truck, like a commercial invoice, with one or more files:
  PDFs, or JPG and PNG photos of its pages. Up to 20 MB each and 20 files at a time.
  Documents are found by truck number, month and type, and show on the truck's page in the
  Business Book.
- **On a phone**, "Take a picture" and "Scan a document" open the camera. Each photo is added
  to the list, so all the pages go up together. Photos are made smaller before they are sent,
  and a scan is turned black and white with bright paper, so it is easy to read.
- **Checks**: the platform looks at the first bytes of every file, so a file named `.pdf`
  that is really something else is refused.
- **Privacy**: files are saved in `private_files/`, not in `media/`, so they have no web
  address. They only open through the Documents pages, for the company's own managers and
  field officers. A file can be removed by a manager or by the person who added it.

## Rebranding the platform

The platform's name, logo and colours are kept in three places, so a new brand
does not mean editing pages one by one:

1. **Name and owner**: `PLATFORM_NAME` and `PLATFORM_OWNER`
   in `config/settings.py`, or set them in `.env`.
2. **Logo and icons**: replace the six files in `static/img/brand/` and keep the same file names:
   - `logo.png`, the full colour logo, at the top of the side menu
   - `logo-white.png`, the version for dark backgrounds, on the sign in pages
   - `logo-mark.png`, just the symbol from the colour logo, for the small side menu
   - `logo-mark-white.png`, just the symbol from the white logo
   - `favicon.png`, 32 by 32 pixels, for the browser tab
   - `icon-180.png`, 180 by 180 pixels, for phone home screens
3. **Colours**: the six values in `static/css/brand.css`. The workspace and the admin both read them.

Each company's own logo (uploaded on its Company page) is separate from the platform logo.

## The live server

The live site runs on a Hostinger VPS (Ubuntu 26.04). The step by step setup is in the doc
[NCL Clearance: server setup guide](https://claude.ai/artifact/YFBnZekzh5TvaCFvKiWRYj).
The files it uses are in `deploy/`:

| File | What it does |
| --- | --- |
| `ncl.service` | Runs the app with Gunicorn and starts it again after a crash or a reboot |
| `nginx.conf` | Nginx hands out the CSS, JavaScript and logos, and passes the rest to Gunicorn. It never serves `private_files/`, and it allows uploads of up to 400 MB |
| `backup.sh` | Backs up the database, the truck documents and the logos every night, and keeps the newest 14 nights |
| `cron` | The night jobs: the backup at 01:30, fee reminders at 07:00, and removing old sign ins on Sundays |
| `update.sh` | Brings the live site up to date: backup, new code, packages, database tables, static files, restart |

Where things live on the server:

```
/srv/ncl/app             the code from GitHub, with the .env settings file
/srv/ncl/venv            the Python packages
/srv/ncl/private_files   truck documents (only the app can open them)
/srv/ncl/media           company logos
/srv/ncl/backups         one folder per night, the newest 14
/srv/ncl/logs            what the night jobs wrote
```

To put new code live, push it to GitHub, then on the server run `bash /srv/ncl/app/deploy/update.sh`.

## Credits

- Logo and colours: National Carrier Logistics Ltd (`static/img/brand/`, `static/css/brand.css`)
- Font: Poppins by Indian Type Foundry, SIL Open Font License (`static/fonts/OFL-LICENSE.txt`)
- Icons: Material Symbols by Google, Apache License 2.0 (`static/icons/LICENSE.txt`)
