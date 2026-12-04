# NetPulse Django

This is an independent Django learning project. It uses its own SQLite file,
`django/db.sqlite3`, and does not connect to the earlier NetPulse application.
The settings are intended for local development, not production.

## Setup (Windows PowerShell)

From the `django` folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python manage.py migrate
python manage.py runserver 127.0.0.1:8085
```

Set `DJANGO_SECRET_KEY` in each new terminal before running management commands.
The example generates a fresh local development key without writing it to source.
Changing it invalidates existing signed sessions; keep a stable key securely in
your environment if sessions must survive restarts. Never commit a key.

On Linux or macOS, activate with `source .venv/bin/activate` and set the key with
`export DJANGO_SECRET_KEY="$(python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())')"`.

## Migrations and checks

When models change, review and apply the generated migration:

```powershell
python manage.py check
python manage.py makemigrations
python manage.py migrate
python manage.py makemigrations --check --dry-run
python manage.py showmigrations devices
python manage.py test devices
```

Migrations describe schema changes; `migrate` applies them to the independent
SQLite database. The automated tests use a separate test database.

## Django Admin

Create an administrator interactively, choosing your own username and password:

```powershell
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8085
```

Visit http://127.0.0.1:8085/admin/ and sign in. The Devices page supports the
standard add, edit and delete actions, search by device ID, name or IP address,
and filtering by device type or status. Do not put credentials in source files.

## Dashboard and inventory

Visit http://127.0.0.1:8085/ for the overview and
http://127.0.0.1:8085/devices/ for inventory. Inventory search matches device
ID, name, IP or location; type and status filters can be combined. Add Device
opens the Django Admin creation page and requires an administrator login.

Django's MTV flow is: browser request → URL route → view → model/ORM → SQLite →
template → browser response. The dashboard aggregates the actual database;
filters only affect inventory results.

## Demonstration data

```powershell
python manage.py seed_devices
python manage.py seed_devices
```

The command uses `get_or_create` on device ID and never overwrites an existing
device. On an empty database it creates 15 devices: five of each type, 11 online,
four offline and five locations. The second run creates zero; pre-existing
records can change totals and distributions. The output shows created, existing
and current total counts.

## Django ORM

Open `python manage.py shell` to query devices:

```python
from devices.models import Device
Device.objects.all()
Device.objects.count()
Device.objects.filter(status=Device.Status.OFFLINE)
Device.objects.filter(device_type=Device.DeviceType.ROUTER, status=Device.Status.ONLINE)
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="router")
```

The ORM translates these calls into SQL `SELECT`, `COUNT` and `WHERE` queries;
`icontains` is a case-insensitive substring match.

For programmatic creation, supply the required ID, name, type, IP address and
location. Status defaults to `Online`. Use `full_clean()` to validate choices and
IP addresses before saving; the database enforces unique device IDs.

## Screenshot checklist

- Overview with live total, status and location cards.
- Inventory with a search and combined type/status filters, plus Clear filters.
- Django Admin devices list and Add Device page (never capture passwords).
- First and second seed outputs, check and test results.
