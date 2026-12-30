# SK Electricals & Hardwares — Website

Django 5.2 LTS website for **SK Electricals & Hardwares**, 2/123, Kolathur Main Road, Mambakkam, Chennai - 600127.

## 1. Run it on your computer

Requirements: **Python 3.12+**.

```powershell
# 1. Activate the virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# If setting up from scratch:
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1
# python -m pip install -r requirements.txt

# 2. Create your .env file (first time only)
Copy-Item .env.example .env
# Edit .env and replace DJANGO_SECRET_KEY with a random key:
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# 3. Create database tables and load confirmed shop details, categories & brands
python manage.py migrate
python manage.py seed_shop

# 4. Create the first staff/admin account (choose your own strong password)
python manage.py createsuperuser

# 5. Start the website
python manage.py runserver
```

- Public website: `http://127.0.0.1:8000/`
- Customer login: `http://127.0.0.1:8000/login/`
- Shop staff login (not linked anywhere on the public site): `http://127.0.0.1:8000/shop-admin/login/`

Run automated tests anytime:

```powershell
python manage.py test
```

## 2. How to add products, photos, hours & holiday notices

Log in at `/shop-admin/login/` with your staff account. The dashboard shows **New enquiries first**, then quick buttons:

- **Add a product:** Click **+ Add a product**. Leave **Price** blank to display `"Ask for price"`. Add size/spec rows at the bottom (e.g. `Sweep` → `1200 mm`). Uploaded photos are automatically resized and converted to WebP (max 5 MB, images only).
- **Bulk import products (CSV):** Click **Import products (CSV)** → **Download sample CSV**. Required columns are `name` and `category`. Write specs like `Sweep: 1200 mm | Colour: White`. If any row has a mistake, nothing is changed until you fix it.
- **Change opening hours:** Click **Change opening hours**, update times directly in the table, and save. The Home and Contact pages update `"Open now / Closed"` automatically using India time (`Asia/Kolkata`).
- **Post a holiday notice:** Click **Post a holiday notice**, pick dates, and save. Leave **"Show shop as Closed during these dates"** ticked to show Closed automatically.
- **Reset a customer password:** Click **Reset customer password** → click **Reset password** next to the customer → enter a new password and share it with the customer directly. (Customers never get staff access.)
- **Import photos from `/photos`:** Drop real photos into the `photos/` folder named:
  - `shopfront.jpg` (or `.png` / `.webp`)
  - `category-<slug>.jpg` (e.g. `category-fans.jpg`)
  - `brand-<slug>.png` (only for approved brand logos)
  - `product-<slug>.jpg`
  Then run:
  ```powershell
  python manage.py import_photos
  ```

## 3. Colours

The site currently uses provisional hex colours editable directly under **Shop details** in staff admin (no code edit needed):
- Main colour: `#16324F`
- Accent colour: `#B45309`

Once you have a signboard photo, update those two fields in staff admin to match it.

## 4. Put it online (production checklist)

1. Set a real strong `DJANGO_SECRET_KEY` in `.env` and keep `DJANGO_DEBUG=False`.
2. Set `DJANGO_ALLOWED_HOSTS` (e.g. `skelectricals.in,www.skelectricals.in`), `DJANGO_CSRF_TRUSTED_ORIGINS` (`https://skelectricals.in,https://www.skelectricals.in`), and `SITE_URL=https://skelectricals.in`.
3. Enable HTTPS flags in `.env`:
   - `DJANGO_SECURE_SSL_REDIRECT=True`
   - `DJANGO_SESSION_COOKIE_SECURE=True`
   - `DJANGO_CSRF_COOKIE_SECURE=True`
   - `DJANGO_SECURE_HSTS_SECONDS=31536000` (once HTTPS is verified)
4. If running behind Nginx/Caddy, set `DJANGO_TRUSTED_PROXY_COUNT=1` so rate limiting uses the real visitor IP.
5. Collect static files:
   ```bash
   python manage.py collectstatic --noinput
   ```
6. Run the app server:
   - Linux server: `gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 2`
   - Windows server: `waitress-serve --listen=127.0.0.1:8000 config.wsgi:application`
7. **Important security rule:** Never expose `private_uploads/` in your web server config! Handwritten list photos are stored outside `media/` and served only through Django after checking staff or owner permissions.
8. Back up `db.sqlite3`, `media/`, and `private_uploads/` regularly.
