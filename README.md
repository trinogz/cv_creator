# Job Applications

Local-first desktop app for tracking one person's job search. The recruitment rules live in a Python library so a later web client can use the same records, timeline, and import behavior without rewriting them.

## Layout

- `core/` is the `jobtracker` package: domain rules, SQLite, migrations, and CSV import. It has no runtime dependencies.
- `desktop/` is the Tauri 2 shell. The interface is React, TypeScript, and Vite, styled with plain CSS.
- `desktop/bridge/` is the Rust client. It keeps one Python process running and talks to it with newline-delimited JSON.

Plain CSS is intentional. A component library would be another dependency for a single-user desktop screen that is mostly a list, a form, and a timeline.

Migrations are a small runner in `jobtracker.migrations` instead of Alembic, for the same reason: the reusable core stays dependency-free. Each version runs in its own transaction.

The desktop shell uses the stdio adapter. `python -m jobtracker --http 127.0.0.1:8765` serves the same methods for browser development and for a future web app. That adapter only binds to localhost.

## Recruitment model

A company can be unknown. A recruiter is an optional contact on an application, not a required person record. Compensation keeps the original text and, when it can be read, an amount or range, a currency, and a pay period. Chances are Low, Low/medium, Medium, or High.

Status is not a column. It is the latest timeline event. On the same day, the event recorded later wins. Older events remain when the status changes.

An application can have an application date, only an invitation, only a rejection, or no events at all. A rejection is a logical delete: the row stays in the database and leaves the list.

### Events

These are enough for the current spreadsheet:

- Application submitted
- Application viewed
- Recruiter contacted
- Screening
- Interview scheduled
- Interview completed
- Interview canceled
- Technical assessment
- Offer received
- Rejection received
- Application withdrawn

`invitation_date` (the sheet's contact date) is stored as **Recruiter contacted**. Change the event type in the timeline if it was actually a screen.

Follow-up, offer declined, and no-response are not in the sheet. Event types are checked by the schema, so adding them later is a migration rather than a new column. The model can take them when you want them.

The list leaves out an application whose current status is more than three weeks old. The date that counts is the latest event, whatever that status is. A line on the left of each row shows that wait: green in the first week, orange in the second, and red in the third. That same date orders the list, newest first, so a screening dated after another role's application appears above it. A favorite stays on the list. The row stays in the database either way. A rejected application stays stored and is left off the main list. Choose Rejected in the status filter to see it.

### Spreadsheet

| CSV column | Record |
| --- | --- |
| company | Company name. `?`, blank, and `None` are unknown. |
| recruiter | Optional contact on that application. |
| position | Job title. Required. |
| application_date | Application submitted. |
| invitation_date or contact_date | Recruiter contacted. |
| rejected_date | Rejection received. The application stays stored and leaves the list. |
| job_type | Employment type. `None` is unknown. |
| salary | Compensation text, parsed when it has an amount. `?` and `None` are unknown. |
| platform | Where the role was found. |
| notes | Free text. |
| chances | Low, Low/medium, Medium, or High. |

Dates in the sheet are day-first, `DD/MM/YYYY`. ISO dates are also accepted.

Importing the same file again skips rows that are already stored. It does not overwrite edits.

## Run the tests

```bash
make test
```

That runs the Python suite, the Vitest suite, and the Rust bridge tests.

## CV

The **CV** section reads the db2cv contract (`../db2cv/data/cv.json`). Role and language are selects; Python Web Developer and English open first. A role keeps only the jobs written for that role. Skills on that role, and on each job, can be added with the plus at the end of the chips, then renamed or removed. A skill added on the role is added to each job of that role. A skill added on a job stays on that job. A description can be attached to more than one skill on the job. An icon on the right opens a checklist, and a mark shows each skill that is on. The skill that line mentions most specifically is listed first. On a new description, that menu also has a New skill field. Add, or Enter in the description, saves the line and adds any new skill to that job. Check the description to include it in the PDF, or leave it off. Descriptions from `db2cv/template/01experience.tex` are included even when that file comments them out; a commented line starts switched off. The file icon beside Language compiles the CV. It is green when the PDF matches the current CV, orange when an older PDF is still there, and gray when there is no file. Green and orange show the last compilation as `last: 10 dec`. A green icon opens the PDF; the other colors compile it. Compilation copies `db2cv/template` (`00cv.tex`, experience, education, projects, and the class), comments descriptions that are switched off, restores descriptions that are switched on, and writes a checked description that the template does not contain, including one that follows a commented line. Skills on those descriptions are added to that job's skill line. It then sets the tagline and headline from the selected role and language and builds the PDF with `xelatex`. The preview under the form is that same template. The file lands under `core/.dev/cv/<role>/<language>/` as `<position>_cv_<language>.pdf`, and a copy is kept at `cv/<role>/` in the project root. The position is the role tagline, or the part after `|` when the tagline has one: `python_web_developer_cv_en.pdf`, and `software_dev_cv_en.pdf` for a tagline ending in Software Dev. A green icon opens that file in the browser.

## Use it in a browser

```bash
make dev
```

That starts the API and the interface in the same terminal. Ctrl+C stops both. `make stop` stops them if that terminal is gone. Open http://127.0.0.1:1420/jobs. The CV is at http://127.0.0.1:1420/cv, and a refresh stays on that page. The dev database is `core/.dev/applications.db`. CSV import stays available on the Python service; the window does not show import buttons.

## Desktop window

On Pop!_OS and other Debian-based systems, Tauri needs the WebKitGTK 4.1 development packages:

```bash
sudo apt install libwebkit2gtk-4.1-dev build-essential curl wget file libssl-dev libayatana-appindicator3-dev librsvg2-dev patchelf libgtk-3-dev
```

Then:

```bash
cd core && uv sync --extra dev
cd ../desktop && npm install
npm run tauri dev
```

The window stores its database in the XDG data directory for `dev.local.jobapplications`. Python is taken from `JOBTRACKER_PYTHON`, otherwise `core/.venv/bin/python`, otherwise `python3` with `core/src` on `PYTHONPATH`.

This environment has the WebKit 2.4.0 runtime (`libwebkit2gtk-4.0`) and not the 4.1 headers, so the native window was not launched here. The interface was checked in the browser against the same frontend and the Python core.

## Privacy

There is no account and no remote API. The SQLite file stays on this computer.
