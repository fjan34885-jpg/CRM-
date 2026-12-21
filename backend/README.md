# DeepVision CRM backend

DeepVision CRM is a database-backed workforce platform using PostgreSQL, SQLAlchemy, and Alembic. Implemented workflows include database-backed login with Argon2 and mandatory TOTP, persistent HTTP-only sessions, backend RBAC, employees, attendance, leave, projects/tasks, interns, meetings and action items, announcements, notifications with per-user read state, reports/CSV exports, company settings, work schedules, designations, private document uploads/downloads, and audit logs. Legacy sales/demo routers are disabled by default.

## Local setup

1. Copy `.env.example` to `.env` and set `DATABASE_URL` for the existing `project1` PostgreSQL database. Do not commit `.env`.
2. Generate an MFA-encryption key and add it to `.env`:

   ```powershell
   .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Use this value for `MFA_ENCRYPTION_KEY`. Local HTTP development uses `APP_ENV=development` and `SESSION_COOKIE_SECURE=false`. Before deployment, set `APP_ENV=production` and `SESSION_COOKIE_SECURE=true`, terminate HTTPS at a trusted reverse proxy, and restrict `CORS_ORIGINS` to the deployed frontend. The API refuses to start outside development/test when secure cookies are disabled or misconfigured. Configure SMTP before offering password resets.
3. Install backend dependencies if needed:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. Apply the additive schema migrations:

   ```powershell
   .\.venv\Scripts\alembic.exe -c alembic.ini upgrade head
   ```

   Migrations add tables and do not drop existing tables. Downgrades are intentionally disabled to avoid accidental data loss. Back up the database before applying schema changes.
5. Create the initial admin interactively. Enter an email and a private password at the prompts; no credentials are embedded or printed:

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\create_initial_admin.py
   ```

   To provision the CEO after the admin exists, run:

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\create_initial_ceo.py
   ```

   Create employee accounts through Admin → Employees. No public privileged-user registration or built-in demo credentials are provided. Every account’s first successful password sign-in requires MFA enrollment. The app serves a private enrollment QR code after password verification; scan it with an authenticator app, enter the current six-digit code, and store the one-time recovery codes securely. Never send the QR image, setup key, password, or recovery codes to another person.
6. Start the API:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

   Workforce APIs are under `/api/workforce`; OpenAPI is available at `/docs`. The old in-memory sales demo routes are disabled by default.

7. Start the frontend in a second terminal:

   ```powershell
   Set-Location ..\frontend
   npm run dev
   ```

   Open the Vite URL shown in the terminal. Configure `VITE_API_URL` for the backend host if the frontend and backend do not share the default local API address.

8. Operational workflows:
   - Admins configure leave types, holidays, work schedules, and designations; manage employees, teams, projects, tasks, interns, meetings and action items, announcements, departments, and company settings; and review or safely adjust the ordinary Employee role's allowed permissions. Create Team Lead accounts as employees, then create teams and assign a lead and members in Settings → Teams. The intern form selects active departments and mentors from existing records. Built-in Admin and CEO permission grants are read-only.
   - Employees and interns are restricted to their personal/assigned records by backend authorization. Intern access is represented by an employee-role account linked to an intern record; it does not grant an employee profile or attendance check-in.
   - Team Leads can manage attendance, leave, projects, tasks, interns, meetings, and reports only within teams they lead. They cannot manage roles, configure company settings, or delete core company data. Employee users can create tasks assigned only to themselves, log time to their own tasks, and update their own contact and emergency-contact details.
   - CEOs receive executive reporting and read-only meeting/organizational views, with announcement publishing available. Data exports require the configured export permission and are recorded in export and audit logs.
   - Leave requests account for weekends and configured holidays, reserve pending balances, update usage only after approval, prevent self-approval, and create audit records. Task progress, comments, and time logs are available to assigned users; task creation, assignment, and time logging are audited.
   - Employee documents, project documents, and task attachments are stored outside the static web root and require an authenticated, authorized download. Uploads are limited to PDF, PNG, JPEG, UTF-8 TXT, or DOCX and 10 MB per file. Meeting action items are scoped to participants/assignees, and notification read state is private to each user.
   - Intern, meeting, and announcement APIs are available in the role-specific UI. Meeting notes are published to meeting participants; announcements are filtered by department. The intern stipend is only returned to Admin users.

## Current limitations

- Project templates, milestones, categories, and client financial records are not yet implemented. Projects currently provide basic client labels, membership, dates, status, and progress through tasks.
- Meeting rooms, recurring schedules, and calendar-provider integrations are not implemented. Meeting invitations, join links, agendas, notes, and action items are available without those configuration/integration features.
- CEO approval workflows for high-value expenses, hiring requests, and policy changes are not implemented; existing approvals are primarily leave and team workflow approvals.
- Backup/restore orchestration, external integrations, and data-import workflows are not implemented. Exports and audit logs are available subject to role permissions.
- Password reset delivery requires working SMTP configuration; without SMTP, a user cannot receive an emailed reset link.
- Meeting reminders are not delivered by a background scheduler. The UI can display scheduled meetings, but reminder delivery must be configured separately.
- Uploaded files receive extension, MIME, size, and basic signature checks, but are not scanned by an antivirus or content-disarm service. Keep uploads private and add a malware-scanning service before production use.
- Live integration is database-backed, but test coverage uses an isolated SQLite test database; PostgreSQL connection and Alembic migration checks are separate.

## Verification

From the project root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest .\backend\tests -q
Push-Location .\backend
.\.venv\Scripts\alembic.exe -c alembic.ini check
Pop-Location
```

The migration check must use the configured development database. The test suite creates isolated SQLite databases and does not modify `project1`.
