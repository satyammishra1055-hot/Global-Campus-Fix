# Global Campus Fix — Full Project (V2)

A Flask-based campus issue reporting and maintenance tracking system. It includes student, staff and admin workflows, photo evidence, complaint grouping, status history, QR-based room prefill, notifications, CSV export and a scheduled escalation command.

## Included in this project

- Student registration/login and personal complaint dashboard.
- Complaint form with room/facility, category, priority, description and up to **15 photos per upload** (JPG/PNG/WEBP); browser previews and mobile camera capture hint.
- Locations preloaded from the agreed list: A101–A110, A201–A210, A301–A310, C101–C120, Auditorium, Seminar Hall, Waiting Area, NCC Room, Staff Room, Garden, Playground, Canteen and Canteen Washroom.
- Categories include Electrical, Plumbing, Furniture, Cleanliness, Smart Class/Projector, Internet/Wi-Fi, Civil/Building and Other.
- Every student submission remains an individual complaint with a unique tracking ID.
- Similar active complaints are grouped using location + category, so management can see repeated reports without deleting individual submissions.
- Staff dashboard is restricted to the staff member's department.
- Admin can manage staff accounts, reassign department/staff and view the campus overview.
- Status workflow: Pending, Assigned, In Progress, Resolved and Rejected. Rejection and resolution require a note.
- Status history, student notifications, and student reopen request after resolution.
- Evidence and resolution photos are stored as files; database stores their filenames/metadata.
- Admin QR page generates a QR image for every room/facility. Scanning opens the report form with that location preselected (student must sign in).
- Admin CSV export.
- Scheduled escalation command for overdue unresolved complaints.
- CSRF protection, password hashing, role checks and upload image validation.
- SQLite default for easy local start; MySQL can be configured with DATABASE_URL.

## Windows setup (VS Code / PowerShell)

1. Extract `Global-Campus-Fix-V2.zip` to a normal folder, for example `C:\Global-Campus-Fix-V2`.
2. Open that folder in VS Code.
3. Open Terminal → New Terminal.
4. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use Command Prompt terminal and run:

   ```cmd
   .venv\Scripts\activate.bat
   ```

5. Install packages:

   ```powershell
   py -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

6. Create your environment file:

   ```powershell
   copy .env.example .env
   ```

7. Open `.env` and change `SECRET_KEY` to a long random value. Keep `DATABASE_URL=sqlite:///global_campus_fix.db` for the first local run.
8. Start the website:

   ```powershell
   py run.py
   ```

9. Open `http://127.0.0.1:5000` in your browser.

The database is created automatically on first start. To initialize explicitly, use `flask --app app init-db`.

## Demo accounts (local evaluation only)

| Role | Email | Password |
|---|---|---|
| Admin | admin@campusfix.local | Admin@12345 |
| Student | student@campusfix.local | Student@12345 |
| IT staff | itstaff@campusfix.local | Staff@12345 |
| Electrical staff | electrical@campusfix.local | Staff@12345 |

**These are public demo credentials. Change/remove them before any internet deployment.** Demo accounts are created when `BOOTSTRAP_DEMO_DATA=true`. Set it to `false` in production after creating your real admin through a controlled process. Do not allow public self-registration to create admin/staff accounts; the public registration page only creates student accounts.

## Escalation schedule

Escalation is intentionally a separate command so a production host can run it as a scheduled job without starting duplicate schedulers in every web worker.

Run manually:

```powershell
flask --app app run-escalations
```

Schedule this command hourly using your hosting provider's cron/job scheduler. The command marks overdue active complaints as escalated and notifies admin users. Configure `ESCALATION_HOURS` in `.env`. For production, use a host that supports scheduled jobs and persistent storage/database.

## MySQL configuration

Install and create a database/user with your hosting provider, then set `DATABASE_URL` in the host's environment variables. Example format:

```text
mysql+pymysql://DB_USER:DB_PASSWORD@DB_HOST:3306/DB_NAME?charset=utf8mb4
```

Do not put production passwords in source code or commit `.env` to GitHub. Use database migrations (e.g. Flask-Migrate/Alembic) before evolving a production database; this starter currently uses `db.create_all()` for first-run convenience.

## Deployment checklist

- Deploy to a Python-capable host (e.g. Render or another WSGI host) using `gunicorn app:app` as the start command.
- Set `SECRET_KEY`, `DATABASE_URL`, `BOOTSTRAP_DEMO_DATA=false`, `ESCALATION_HOURS` and upload configuration as host environment variables.
- Use a managed MySQL database or another persistent production database.
- Configure persistent disk/object storage for uploads. The local filesystem may be ephemeral on some free hosting plans.
- Enable HTTPS. Browser camera capture and QR links must use the final public HTTPS URL.
- Set up the hourly `flask --app app run-escalations` scheduled job.
- Create real admin/staff accounts and restrict staff access to approved college email addresses.
- Add privacy notice, retention policy and college approval for student photos/data.
- Test backup/restore, file limits, access permissions and mobile camera flow before real use.

## Important scope notes / honest limitations

- Grouping is a useful first-pass rule based on the same location + category and an active group. It is **not AI image recognition** and may group different issues in the same room/category. Management should verify a group before treating it as one repair task. Individual reports are retained.
- “Duplicate detection” here means rule-based grouping, not guaranteed detection of identical incidents.
- Photo limit is 15 per submission, not unlimited. Total HTTP request is capped at 50 MB by default; change only after considering hosting/storage limits.
- QR images are generated dynamically and point to the site's current external URL. Generate/download final QR codes after deployment so they contain the permanent HTTPS domain.
- Escalation only runs when the scheduled command is actually invoked by a host scheduler. It is not a background process on its own.
- Notifications are in-app notifications, not SMS, WhatsApp or email.
- Analytics are database-backed counts and simple workload bars, not a full BI/reporting suite.
- Staff/admin accounts are created by admin. Student registration is open in this prototype; add college email verification/approval before public use.
- No real college accounts, domain, hosting, production database, mail/SMS provider or campus approval are included.
- This is a substantial college-project prototype, not a security-audited production system. Arrange a review before collecting real student data.

## Separate role portals and sessions

The app provides role-specific sign-in URLs. Each portal uses a separate signed session cookie, so signing into one role in another tab in the same browser profile does not overwrite the other role's session.

- Admin: `/admin/login`
- Staff: `/staff/login`
- Student: `/student/login`

After login, each role remains under its own URL prefix. Keep admin pages under `/admin/...`, staff pages under `/staff/...`, and student pages under `/student/...` so the correct role session is selected. The admin dashboard's live complaint polling remains enabled and checks every five seconds.

Footer credit: Created by Satyam.
