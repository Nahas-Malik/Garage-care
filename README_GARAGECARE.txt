GARAGECARE - ROLE-BASED STARTER BUILD
====================================

This version keeps the existing Django project and adds the first GarageCare workflow:
- One login page for all roles (username or email + password).
- Vehicle owners can self-register using the Sign Up page.
- Admin, garage staff and vehicle owners are routed to separate dashboard views.
- A vehicle can be linked to an owner account.
- Part replacement history has fields for dates, mileage, cost and warranty.
- Django Admin exposes garages, user profiles, vehicles and replacements.
- The original Dashdark X dashboard remains available at /api/dashboard/ as a fallback.

WINDOWS SETUP
-------------
Open the folder containing manage.py in VS Code terminal.

  python -m venv venv
  venv\Scripts\activate
  python -m pip install -r requirements.txt

Copy the environment file:

  Copy-Item .env.example .env

Apply the included database migration:

  python manage.py migrate

If Django reports that a migration is missing, run:

  python manage.py makemigrations garage
  python manage.py migrate

Create an administrator login:

  python manage.py createsuperuser

Run the site:

  python manage.py runserver

Open:
  Login:          http://127.0.0.1:8000/
  Owner sign-up:  http://127.0.0.1:8000/signup/
  Admin console:  http://127.0.0.1:8000/admin/
  Old dashboard:  http://127.0.0.1:8000/api/dashboard/

ROLE SETUP
----------
- Django superusers automatically enter the Admin dashboard.
- Owner accounts created through /signup/ receive the owner role.
- Garage staff accounts are created by an administrator in Django Admin.
  Create a User, then create a UserProfile for that user, select role=Garage staff,
  and assign Greenline, Blueline or Pinkline.
- To make a non-superuser administrator, assign role=Admin in UserProfile.

IMPORTANT
---------
The .env file, local SQLite database and virtual environment are not included.
Keep your SECRET_KEY and passwords private. This is a development starter, not a
production deployment. Email/SMS reminders, full garage-side entry forms, automated
reminder scheduling and final end-to-end permission testing are still future work.
