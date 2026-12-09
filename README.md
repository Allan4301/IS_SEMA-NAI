# Sema Nai

A web-based and SMS citizen issue reporting system for Nairobi City County
service delivery. Residents report street lighting, garbage, road and drainage
problems in English or Kiswahili, get a reference number, and receive an SMS
each time the status changes. County staff handle reports on a dashboard, and
the public can see open and resolved issues by ward.

Built for the BBIT project proposal *A Web-based and SMS Citizen Issue Reporting
System for Nairobi County Service Delivery* (Allan Tom, Strathmore University).

## Stack

The stack follows Section 3.5 of the proposal:

| Layer | Technology |
| --- | --- |
| Application | Python 3.12+, Django 5.2 LTS |
| Database | PostgreSQL (SQLite fallback for local development) |
| SMS | Africa's Talking SMS API (incoming callback and outgoing messages) |
| Maps | Leaflet 1.9 (bundled in `static/vendor`) with OpenStreetMap tiles |
| Categorisation | Keyword rules plus a scikit-learn text classifier |
| Frontend | Server-rendered Django templates, plain CSS and JavaScript, mobile first |

## Features

- **Web reporting** with description, optional category, ward, landmark, map pin
  (tap or "use my location") and photo.
- **SMS reporting** from any handset: send the problem and place to the short
  code. The ward is detected from the text. `STATUS SN-XXXXXX` / `HALI SN-XXXXXX`
  checks a report; `HELP` / `MSAADA` explains the format.
- **Reference numbers** like `SN-4F7K9Q`, avoiding look-alike characters so they
  are easy to type on a feature phone.
- **Automatic categorisation and routing** to the responsible department.
  Reports below the confidence threshold go to a **triage queue** for staff.
- **Duplicate grouping**: an open report in the same category within 150 m
  (or same ward and landmark, when there is no pin) in the last 30 days is
  linked to the first report. Status changes pass to every grouped report and
  each resident is notified.
- **Status notifications** by SMS in the resident's language.
- **Staff dashboard**: filter by status, category, ward, channel and triage;
  update status with public or internal notes; recategorise; assign; group or
  separate duplicates. Department staff see only their department.
- **Public ward view** of Nairobi's 85 wards with open and resolved counts, map
  and list, plus a public tracking page that shows no personal data.
- **English and Kiswahili** interface (switch in the header).
- **Django admin** for departments, categories (with keywords), wards and users.

## Getting started

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

python manage.py migrate
python manage.py seed_data          # 85 wards, departments, categories
python manage.py train_classifier   # optional: trains and saves the ML model
python manage.py create_demo_data   # optional: sample reports and staff logins
python manage.py runserver
```

Open http://127.0.0.1:8000. `create_demo_data` prints the demo staff accounts
(`admin`, `customer-service`, and one officer per department). Sign in at
`/accounts/login/`. To create your own admin instead, run
`python manage.py createsuperuser`.

### Using PostgreSQL

```bash
createdb sema_nai
echo "DATABASE_URL=postgres://<user>:<password>@localhost:5432/sema_nai" >> .env
python manage.py migrate && python manage.py seed_data
```

### Trying the SMS channel locally

With `SMS_BACKEND=console`, outgoing messages are printed in the runserver
terminal and stored under *Notifications* in the admin. Simulate an incoming
message the way Africa's Talking sends it:

```bash
curl -X POST http://127.0.0.1:8000/sms/incoming/ \
  --data-urlencode "from=+254712345678" \
  --data-urlencode "to=22384" \
  --data-urlencode "text=Taa haiwaki Kenol stage, Kayole North" \
  --data-urlencode "id=test-1"
```

### Connecting Africa's Talking

1. Create an app in the Africa's Talking dashboard (start with the sandbox).
2. Set `SMS_BACKEND=africastalking`, `AFRICASTALKING_USERNAME`,
   `AFRICASTALKING_API_KEY` and a random `SMS_CALLBACK_TOKEN` in `.env`.
3. Register the callback URLs (the site must be reachable over HTTPS, for
   example through a tunnel such as ngrok while developing):
   - Incoming messages: `https://<host>/sms/incoming/?token=<SMS_CALLBACK_TOKEN>`
   - Delivery reports: `https://<host>/sms/delivery/?token=<SMS_CALLBACK_TOKEN>`

## The classifier

`manage.py train_classifier` trains a character n-gram TF-IDF and logistic
regression pipeline on `reports/data/training_reports.csv`, prints a
cross-validated accuracy next to the keyword rules, and saves the model.
`--include-reports` adds reports whose category staff confirmed.

At intake both methods run: agreement raises confidence, the model alone is
discounted, and anything below `CLASSIFIER_CONFIDENCE_THRESHOLD` goes to
triage. With the small seed dataset (71 examples, written for development),
the keyword rules are more reliable than the model. Collecting a real labelled
set during requirements gathering and testing is what will make the comparison
in Section 3.5.5 meaningful.

## Translations

Interface strings are in `locale/sw/LC_MESSAGES/django.po`. After editing it,
run `python scripts/compile_translations.py` (or `python manage.py
compilemessages` if GNU gettext is installed). To collect new strings, run
`python manage.py makemessages -l sw` (needs gettext).

## Tests

```bash
python manage.py test reports
```

Covers language detection, references, phone numbers, classification,
duplicate grouping, status propagation, ward detection, the SMS callback,
public pages and staff permissions.

## Project layout

```
sema_nai/                 Django settings and root URLs
reports/
  models.py               Report, Reporter, Category, Department, Ward,
                          StatusUpdate, Attachment, Notification, IncomingSMS, StaffProfile
  services/
    intake.py             Report life cycle: create, route, group, update, SMS handling
    classifier.py         Keyword and scikit-learn categorisation
    duplicates.py         Grouping of repeated reports
    notifications.py      SMS messages (English and Kiswahili) and gateway backends
    language.py           English / Kiswahili detection
    references.py         SN-XXXXXX reference numbers
  views.py                Public pages and map data
  staff_views.py          Staff dashboard
  sms_views.py            Africa's Talking callbacks
  data/                   Ward list, departments, categories, training CSV
  management/commands/    seed_data, train_classifier, create_demo_data
templates/                Django templates
static/                   CSS, JavaScript, bundled Leaflet
locale/sw/                Kiswahili translations
```

## Still to confirm

- Department names and which department handles each category, with county staff.
- Ward boundaries: wards are chosen from a list. Loading ward boundary GeoJSON
  would allow the ward to be set from the map pin.
- A real labelled training set for the classifier.
- Hosting for the test deployment (Section 3.2.6).
