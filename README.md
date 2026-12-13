# JobYukti

JobYukti is a personal job finder for Indian students, freshers and early-career candidates. The local setup provides a Streamlit home screen and a private SQLite workspace. See the [development roadmap](docs/ROADMAP.md) for the build order and phase checklists.

## Local setup

From the project root in PowerShell, create the environment and install the app and test dependencies. This setup was developed with Python 3.14.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Start the app with one command.

```powershell
.\.venv\Scripts\python.exe -m streamlit run jobyukti/ui/app.py
```

Open the local address printed in the terminal (normally `http://127.0.0.1:8501`). Opening the app creates the database, resumes folder and exports folder under `data/`. Keep this directory in a private user workspace. Git ignores it, local environment files and Streamlit secrets.

Run the tests from the project root.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Project layout

- `jobyukti/ui/` contains the Streamlit entry point and presentation code.
- `jobyukti/storage.py` initializes local storage.
- `jobyukti/profile/`, `jobyukti/discovery/`, and `jobyukti/matching/` are the personal finder's feature packages.
- `tests/` mirrors component names, starting with `storage/` and `ui/`.
- `docs/phases/` holds phase checklists. Add feature code to its owning package when its phase begins.
- `data/` holds private runtime files. `.streamlit/` holds local UI configuration.

## Candidate profile and recovery

Open **Candidate profile** in the local app. Enter each known fact with its source, select the confirmation checkbox when you can verify it, and save. Leave unknown facts blank. Expired and unconfirmed facts stay visible for review. Use **Jobs I want** for role, location, compensation and employer exclusions, and **Application questions** for reusable responses.

The app keeps the profile, answers, preferences and optional resume together in `data/profile.json`. The **Backups** tab transfers this complete record. Import replaces it after confirmation. JSON exports contain private information in plain text.

Each changed save creates a timestamped backup containing the JSON record and a consistent copy of `jobyukti.sqlite3`. The app displays the backup location. On Windows the default is under your local application data in `JobYukti\backups`. Keep these backups local. For an off-device copy, unlock an encrypted destination such as a BitLocker To Go drive, copy the complete timestamped folder there and lock the drive after copying.

Create an additional snapshot before a schema upgrade. To check or recover an existing snapshot, restore the timestamped folder to a new directory under an existing private parent.

```powershell
.\.venv\Scripts\python.exe -m jobyukti.profile.store backup
.\.venv\Scripts\python.exe -m jobyukti.profile.store restore "<timestamped-backup-folder>" "<new-restore-directory>"
```

To recover a saved profile in the running app, import the restored `profile.json` through **Backups**.


## Find jobs

Open **Find jobs** in the sidebar. **Refresh jobs** checks the connected company boards. Search for a title, company, skill or city. Choose a result and select **Check if this job is still open** to get its official link. For other employers, open their careers page under **Companies**, check the posting and use **Save a job link**. Job discovery runs independently of the profile.

To refresh once from the project folder:

```powershell
.\.venv\Scripts\python.exe -m jobyukti.discovery.store
```

For optional local scheduling on Windows, create a Task Scheduler task that repeats every six hours. Set the program to the full path of the project's `.venv\Scripts\python.exe`, arguments to `-m jobyukti.discovery.store`, and **Start in** to the project folder. Choose **Do not start a new instance** when the task is already running. The command returns a nonzero exit code if a board fails. Review **Companies** for its latest result. Each board keeps its own last successful check, last attempt and rate-limit cooldown.
# Local requirement extraction

JobYukti uses the local Ollama service at `127.0.0.1:11434`. Start Ollama and install `llama3.2:latest` with `ollama pull llama3.2:latest` if it is missing. To use a different installed instruction model, set `$env:JOBYUKTI_MODEL = "model:tag"` in the PowerShell window that launches Streamlit and restart the app. To compare the previous extractor, set `$env:JOBYUKTI_EXTRACTOR = "rules"`. The default is `llm`.

The model sees the posting. JobYukti checks each returned evidence quote against the original text and uses only validated mandatory items for deterministic matching. A rejected item or failed model request sends the verdict to review. A failed request also displays the rule-based checks. Answers still require your confirmation.

**Cost per posting** is $0 in API fees with this local configuration. A first extraction uses your computer's time and electricity. Repeat reads use JSON files under `data/extraction-cache`, keyed by the full posting text, model tag, prompt and schema. Select a new tag or clear the cache if you replace the model weights under an existing tag.
