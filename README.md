# IELTS Performance Centre

A private study application for IELTS Academic and General Training. It runs on your own computer at <http://127.0.0.1:9000> and stores everything there.

All bands in the application are **practice estimates**. They are not official IELTS results.

## Start

You need Windows 10 or 11 (64-bit) and a current version of Chrome or Edge.

1. Unpack the ZIP file into a normal folder, for example `C:\IELTS`. Do not use a OneDrive folder, because OneDrive can lock database files.
2. Double-click `start.bat`.
3. Create your account in the browser window that opens.

The first start needs the internet and takes several minutes. It adds what is missing, and asks first before it installs Python or downloads PostgreSQL:

- **Python 3.13**, only if Python 3.11 or newer is missing (through the Windows package manager).
- **PostgreSQL 17**, only if PostgreSQL 14 or newer is missing (about 390 MB, into the folder `runtime`).
- The Python packages, into the folder `.venv`.

Later starts work without the internet.

| File | Purpose |
| --- | --- |
| `start.bat` | Starts the database and the application and opens the browser |
| `stop.bat` | Stops both |
| `restart.bat` | Stops and starts again |
| `backup.bat` | Saves the database and all recordings in one ZIP file |
| `restore.bat` | Shows the backups and restores the one you choose |
| `reset-password.bat` | Sets a new password for an account |
| `install-offline-transcription.bat` | Optional: adds speech recognition that works offline |

## What works offline and what needs an AI service

| Works offline | Needs an AI service (optional) |
| --- | --- |
| All exercises, tests, mock exams, timers and recordings | Examiner feedback on ideas, arguments and naturalness |
| Marking of listening, reading and grammar | Improved versions of your own answers |
| Check for frequent grammar and spelling mistakes | New questions, passages and exercises |
| Estimated writing and speaking bands from measurable features, with low confidence | Complete word entries with translation |
| Vocabulary, spaced repetition, planner, statistics, backup | Pronunciation band, only with a model that receives the audio |

The offline check knows many frequent mistakes of learners. It does not find every mistake, and it cannot judge the quality of your ideas.

**Pronunciation is never estimated from text.** Without an audio model the result says that this criterion was not assessed.

### Set up the AI examiner

Open **Settings > AI examiner**, choose Claude or a service with an OpenAI-compatible interface, enter your API key and press **Test connection**. The key is stored encrypted on your computer and is never sent back to the browser. Your answers are sent to the service only when you ask for AI feedback. The provider may charge for each request.

### Transcription

You choose the method under **Settings > Audio and transcription**:

- **I type the transcript myself**: works offline.
- **Live, by the browser**: fast, but Chrome sends the audio to Google and Edge sends it to Microsoft. The application asks before the first use.
- **On this computer (Whisper)**: works offline. Run `install-offline-transcription.bat` once; the model is downloaded at the first use (about 480 MB).
- **Online service**: an OpenAI-compatible service with your own key.

Speech recognition often leaves out hesitations and small mistakes. Correct the transcript before the assessment.

## Your data

Everything is in the folder `data`: the database, the recordings, the backups and the logs. Nothing important is kept only in the browser.

- Answers are saved while you type, and recordings every three seconds while you speak. An interrupted recording is offered again afterwards.
- The first start of each day makes an automatic backup. The newest 14 are kept in `data\backups`.
- Deleted items go to the recycle bin in Settings.
- A restore first saves the current state as a safety backup.

A backup on the same disk does not help if the disk fails. Copy a backup file to another disk from time to time.

**Move to another computer:** run `backup.bat`, copy the ZIP file from `data\backups`, install the application on the new computer, then add the file under **Settings > Backup and data** and restore it. API keys must be entered again.

**Update:** run `stop.bat`, unpack the new version over the old folder, then run `start.bat`. The folder `data` is not touched, and a backup is made before the database changes.

## If something does not work

| Problem | Solution |
| --- | --- |
| Port 9000 is used by another program | Copy `.env.example` to `.env` and set `IELTS_PORT` to another number |
| The microphone does not record | Allow the microphone in the address bar, then use **Settings > Audio > Test microphone** |
| No voice reads the questions | Install an English voice in Windows under **Time & language > Speech** |
| The application does not start | Read the message in the window; details are in `data\logs` |
| Forgotten password | Run `reset-password.bat` |

## For developers

- `backend`: Python, FastAPI, SQLAlchemy, Alembic migrations, PostgreSQL.
- `frontend`: React, TypeScript, Tailwind CSS, Radix UI, Recharts. The built version is in `frontend/dist`, so users do not need Node.js.
- `scripts/manage.py`: does the work of all `.bat` files.

Build the interface after a change:

```bash
cd frontend && npm ci && npm run build
```

Run the tests with an empty test database:

```bash
pip install -r backend/requirements-dev.txt
```

```bash
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/ielts_test python -m pytest backend/tests
```

The licences of the included data and libraries are in `THIRD-PARTY-NOTICES.md`.
