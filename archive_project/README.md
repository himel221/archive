# Bank Digital Archive

Django 6 records-management system: departments → categories → folders → documents, with
role-based access control, a complete activity log and a login log.

## Running locally

```bash
cd archive_project
../archive/Scripts/python.exe manage.py migrate
../archive/Scripts/python.exe manage.py runserver
../archive/Scripts/python.exe manage.py test archive_app   # 28 tests
```

## Roles (editable at **Roles & Permissions**)

| Role | Scope | Summary |
|---|---|---|
| System Administrator | All departments | Everything, including role/permission management |
| Archive Administrator | All departments | Everything except creating/editing/deleting roles |
| Compliance Auditor | All departments | Read-only records, users, roles, access review, all logs, CSV export |
| Department Manager | Own department | Full CRUD on documents and folders, activity log |
| Records Officer | Own department | View, download and upload documents |
| Read-only User | Own department | View, download |

* Roles without **Access all departments** only see records of the department assigned to the user.
  A department-scoped user with no department sees nothing until an administrator assigns one.
* Confidential documents are visible only with **Access confidential documents** (or to their uploader).
* Django superusers always have every permission.

## Permission model: module × View / Create / Edit / Delete

Every module has its own **View / Create / Edit / Delete** rights, plus a few special rights:

| Section | Module | Special rights |
|---|---|---|
| Workspace | Dashboard, Documents, Folders | Documents: Download, All departments, Confidential |
| Master Data | Departments, Categories, File types | |
| Administration | Users, Roles & permissions, Department access | Users: Approve sign-ups; Department access: Access review |
| Audit & Compliance | Activity log, Login log | Export CSV |

* **View** controls whether the module appears in the sidebar at all. Create/Edit/Delete (and special rights)
  switch View on automatically; removing View clears the whole module.
* Buttons follow the rights too: e.g. a user with Departments *View* only sees the list without Add / Edit / Delete.
* **Per-user exceptions** (`/users/<id>/permissions/`): give or remove individual rights for one person without
  creating a new role. Differences from the role are highlighted, and "Reset to role defaults" removes them.
  Effective rights = role rights + added − removed.
* Someone without Dashboard access lands on the first module they are allowed to open.

## Access Control module

| Page | Required right | Purpose |
|---|---|---|
| Roles & Permissions (`/roles/`) | Roles: View (change: Edit, new/duplicate: Create, delete: Delete) | Pick a role, tick its rights in the grid, with presets (No access / View only / Full access), per-row and per-column toggles, and a live "Members will see" preview |
| Permission Matrix (`/access/matrix/`) | Roles: View (save: Edit) | Every role side by side, grouped by module |
| User permissions (`/users/<id>/permissions/`) | Users: View (change: Roles: Edit) | Per-user exceptions to the role |
| Overview (`/access/`) | Department access: View or Roles: View | Access KPIs, risk alerts, users per role, recent access changes |
| Department Access (`/access/grants/`) | View; Grant = Create; Revoke = Delete | Time-limited access to extra departments with mandatory justification |
| Access Review (`/access/review/`) | Department access: Access review | Effective access of every account for periodic certification, CSV export |

Safeguards:
* The System Administrator role can't be edited or disabled.
* Nobody can change their own role or their own individual permissions, or remove permission-editing rights from their own role.
* Nobody can hand out a right they don't hold themselves (no privilege escalation).
* A disabled role immediately gives its members zero permissions, and expired grants stop working automatically.
* Every change is written to the activity log, with the rights that were added and removed, and the affected user is notified.

## Security features

* Self-registration creates an inactive account that an administrator approves (and assigns role/department).
* Accounts lock for 15 minutes after 5 failed sign-ins; sessions expire after 30 minutes of inactivity.
* Administrator-created accounts and administrator password resets force a password change at next sign-in.
* Deactivating a user ends all of their active sessions immediately.
* Archived files are **never** served from `/media/`; every view and download goes through
  `/api/download/<id>/`, which checks permissions and writes to the activity log.

## Audit

* **Activity Log** (`/logs/activity/`): uploads, views, downloads, searches, edits (with field-level diffs),
  deletions, master-data changes, user/role changes and denied access attempts.
* **Login Log** (`/logs/login/`): successful and failed sign-ins, lockouts, sign-outs, session timeouts and
  forced sign-outs, with IP, browser, OS and device.
* Both support filtering and CSV export, and are read-only in the Django admin.

## Production configuration (environment variables)

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | **Required** in production |
| `DJANGO_DEBUG=0` | Disable debug mode |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://archive.example.com` |
| `DJANGO_SECURE=1` | Secure cookies, HSTS and HTTPS redirect (behind TLS) |
| `ARCHIVE_TRUST_X_FORWARDED_FOR=1` | Use the proxy's client IP in logs (only behind a trusted proxy) |
| `ARCHIVE_MAX_UPLOAD_MB`, `ARCHIVE_IDLE_TIMEOUT_MINUTES` | Upload limit / idle timeout |
| `ARCHIVE_ALLOW_SELF_REGISTRATION=0` | Disable the public "Request an account" page |

When deploying behind a web server, serve `/static/` and `/media/profile_pics/` only —
**do not expose `/media/documents/`**.
