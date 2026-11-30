# Installation (local development)

Prerequisites: Oracle Database 21c XE running with PDB `XEPDB1`, SQL*Plus on PATH, Oracle 64-bit ODBC client/driver and a system or user DSN named `EduSphereOracle` connecting to `//localhost:1521/XEPDB1`, Python 3.12 (matching 64-bit driver), Node.js 22 and npm. This is not a cloud deployment guide.

## 1. Create a fresh database

Use a separate Oracle instance/PDB if an existing EduSphere database is installed. The script requires the exact PDB name XEPDB1 and the expected users. It refuses to use an existing owner or app user. Do not drop users or tables to make the installer run. Oracle DDL commits independently; if any step fails, stop and inspect the error rather than rerun on a partially installed schema.

From the extracted repository root, in a terminal:

```powershell
sqlplus -L SYSTEM@//localhost:1521/XEPDB1 "@Database/create_users.sql"
sqlplus -L EDUSPHERE_OWNER@//localhost:1521/XEPDB1 "@Database/install.sql"
sqlplus -L EDUSPHERE_OWNER@//localhost:1521/XEPDB1 "@Database/verify.sql"
```

Each command prompts for the relevant password. Run them **one at a time**, checking the exit status (`$LASTEXITCODE` in PowerShell), Oracle/SQL*Plus errors and the markers `PASS: ATLAS_FRESH_INSTALL_76_TABLES` and `PASS: ATLAS_DATABASE_VERIFIED` before continuing. The user-creation script prompts for separate strong Oracle passwords; for SQL*Plus substitution safety use long unique passwords with letters, digits and underscores only (start with a letter). Do not use the same password for both users. The installer includes all tables, indexes, constraints, triggers, procedures, functions and runtime grants in dependency order, retaining intermediate structural checks. The fresh database contains no copied student or grade data.

## 2. Set up the first administrator

```powershell
python Database/provision_admin.py
sqlplus -L EDUSPHERE_OWNER@//localhost:1521/XEPDB1 "@Database/admin.generated.sql"
```

Set a new unique application password when prompted by Python. The generated SQL contains a salted PBKDF2 hash only; nevertheless treat it as confidential. Verify `PASS: FIRST_ADMIN_CREATED`, then delete `Database/admin.generated.sql`. Sign in as `ATLAS_ADMIN`. The email is an example.invalid placeholder and is not used for delivery. No default password is provided. Create institutional data and accounts via the administrator workflow. For demonstration only, optionally load `Database/example_grade_scale.sql` as the owner after reviewing its example grading rules; it is not an official institutional scale.

## 3. Configure local runtime

From repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Backend/requirements.txt
Copy-Item Backend/.env.example Backend/.env
Copy-Item Frontend/.env.example Frontend/.env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48)); print(secrets.token_urlsafe(48))"
notepad Backend/.env
```

Enter the **application** Oracle password, not the owner password. Set separate unique values for `DJANGO_SECRET_KEY` and `JWT_SECRET`. Leave local hosts and CORS settings restricted to localhost. All installed institutional flags are enabled for a fresh 76-table database; experimental section-transfer writes, Docker judge and email delivery remain disabled. Do not run `manage.py migrate`: Atlas uses Oracle SQL, not Django ORM migrations.

```powershell
Set-Location Frontend
npm ci --include=optional
npm run build
Set-Location ..
```

Use two terminal windows, both at repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-Backend.ps1
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Start-Frontend.ps1
```

The backend checks the Django configuration and read-only app-account schema before starting on 127.0.0.1:8002. The frontend runs at http://localhost:5173. These are development servers. On Linux, use an equivalent configured Oracle ODBC driver and DSN, `python -m venv .venv`, `source .venv/bin/activate`, `pip install -r Backend/requirements.txt`, private `.env` files, and from Backend run `python manage.py check`, `python scripts/phase50_app_preflight.py --stage 34`, `python manage.py runserver 127.0.0.1:8002`; from Frontend run `npm ci` and `npm run dev -- --host localhost --port 5173 --strictPort`. Linux runtime not validated here.

## 4. Verification

From root: `python scripts/test_install.py`, `python scripts/test_backend.py`. From Frontend (dependencies installed): `node --test ./*.test.mjs src/utils/*.test.mjs`, `node validate_vue.mjs`, `npm run build`. The source checks do not prove Oracle DML or browser workflows. Additional read-only probes in Backend/scripts may require populated fixtures. Historical upgrade-only tests were retired as listed in [REMOVED_LEGACY_TESTS.md](REMOVED_LEGACY_TESTS.md).

## 5. Optional coding judge
See [Preview 3](PREVIEW_3.md) for the new standard and optional specialized images, fixed-program acceptance checks and private configuration. Existing installations should reuse their schema, not execute the fresh-install SQL.
