# Skate Contest - Live Scoring System

A real-time, local-network web application designed to manage skateboarding competitions. It features a complete workflow including competitor registration, live multi-judge scoring via tablets, and an interactive public scoreboard.

## 🌟 Key Features

### 1. Registration & Management (Phase 1)
* **Smart Excel Import**: Instantly load skater lists via `.xlsx` files. The importer supports both single-column category sheets and two-column registration exports (such as HelloAsso `Genre / Gender` + `Catégorie / Category`, consolidating them into labels like `Open U18 years old - Boys` and `Open U18 years old - Girls`). It automatically prioritizes participant names over payer columns (`Nom payeur` / `Prénom payeur`), skips cancelled/refunded orders (`Annulé`, `Remboursé`, etc.) and duplicates, strips emojis from nationalities/names, and displays an import summary in the Control Room.
* **Manual Wildcard Entry**: Add last-minute skaters on the fly directly from the control interface, with a dynamic category input pre-populated from the competition's existing categories (while still supporting custom category names).
* **Event Custom Branding**: Upload a custom event logo (vector, png, jpeg). The logo and competition name are securely stored and automatically pushed to the public scoreboard and official PDF exports to professionalize your event's visual identity.

### 2. Tournament Sandbox & Phase Engine (Phase 2)
* **Tournament Sandbox**: A visual workspace allowing the organizer to filter by category and Phase (Qualifications, Semi-Final, Final).
* **Flicker-Free Drag & Drop (Smart Gaps)**: Easily reassign skaters or change start orders. The system uses a mathematical "dead zone" (hysteresis) and visual transparent borders (`36px` gap with a "Drop Here" indicator) to allow pixel-perfect, fluid reordering without UI glitching.
* **Auto-Qualification Engine (Top N)**: 
    * Automatically extracts the Top X skaters based on their Best Run score in a given phase.
    * **Strict Verification**: The system rigorously ignores "DNS" skaters or those without any valid runs, even if the requested Top N quota is not met. It automatically purges ghost data from previous sandbox tests to guarantee clean heat generation.
    * **Reverse Start Order**: Skaters who qualify 1st will automatically skate last in the next phase (official skate contest rule).
    * **Mathematical Distribution**: Evenly distributes qualified skaters across the new phase's heats, handling remainders mathematically.

### 3. Live Control & Operational Robustness (Phase 3)
* **1-Click "Call to Screen"**: Click "Call" next to a skater in their live heat to instantly push them to the public scoreboard and notify the judges' tablets. Returning to Live Mode from the Sandbox automatically resets the system to **Run 1**.
* **Tablet-Friendly Manual Scoring Override**: Entering judge scores directly from the Control Room automatically validates each valid score on focus change (blur), opens a decimal keypad on touch devices (`inputmode="decimal"`), highlights out-of-range values without blocking alerts, keeps `Enter` quick-advance on desktop, and provides a 1-tap **✔ Validate Scores** button to submit pending entries (especially the last judge).
* **Silent "Quick Edit" (Admin Override)**: Notice a typo in a judge's score 10 minutes later? Click the discrete ✏️ icon in the Live Leaderboard. A modal allows you to fix individual judge scores, update the database, and seamlessly correct the public screen without interrupting the skater currently on course.
* **Safety "Re-Call" Feature**: If an immediate mistake is made, clicking "🔄 Re-Call" resets the current run. The system retrieves the judges' previous score history for that run so they don't have to start from scratch.
* **DNS (Did Not Start) Handling**: Disqualify a skater with 1 click. Assigns a `-1.0` score in the database, locking them at the bottom of the leaderboard and excluding them from future phases.
* **Anti-Deadlock Security**: If a voting session gets stuck, the **⏹️ EXIT LIVE** button sends an asynchronous cancellation signal, clears the server's WebSocket cache, and instantly unlocks the organizer and judge interfaces.

### 4. Reporting & Archiving (Phase 4)
* **1-Click Printables (A4 PDF)**: Instantly generate professional A4 PDF exports for **Start Lists** (grouped by Heat) and **Rankings**. PDFs use system Unicode TrueType fonts to preserve accented European characters (e.g., `Žáčková`, `Dąbrowska`, `Lukeš`), strip non-renderable emojis safely, embed your Event Logo, Event Name, and Category, and use descriptive Start List filenames including both category and phase (e.g., `StartList_Open_U18_years_old-Boys_Qualifications.pdf`).
* **Multi-Tab Excel Export**: Generate an official `.xlsx` results file with one click (one tab per category and phase).
* **Full Traceability**: Exports list the actual rank, individual Run scores (1, 2, and 3), highlight **DNS** skaters in red, and explicitly state if a skater qualified for the next phase.

### 5. 🔄 Event Switching, Archiving & Cleanup
* **New / Switch Event**: Safely close the active competition to create a new one or load a previous archive. Creating or closing an event automatically refreshes the existing competitions selector, purges the organizer's local session cache (and recovers cleanly from stale browser state after a database reset), and broadcasts a wipe signal to connected screens. The SQLite database path is anchored to `backend/skate_contest.db` regardless of the working directory.
* **Manage Competitions (`🗂️ Manage Competitions`)**: Keep the **Load Existing Competition** dropdown uncluttered by displaying only active (non-archived) events, while managing saved competitions from a dedicated modal featuring:
  * **Tabs & Quick Search**: Filter between **Active**, **Archived**, and **All** competitions, search instantly by name or date (e.g., `test`), and inspect **Skaters** and **Categories** counts at a glance.
  * **Archive / Unarchive**: Hide official or past events from the main selector without losing any data, individually or in bulk.
  * **Selective Cleanup & Archive Protection**: Permanently delete selected active competitions with explicit confirmation; archived competitions are protected and must be unarchived first before deletion.
  * **Full DB & Disk Cleanup**: Deleting competitions cascades cleanly through SQLite (`categories`, `competitors`, `pools`, `runs`, `scores`) and removes associated logos, Excel exports, and generated PDF files.

---

### ⚡ Advanced Tournament Features

* **Magnified Branded Podium:** Celebrating the winners is essential. The final Podium view proudly displays the event logo and dynamically includes the active category in the leaderboard title (e.g., "FINAL OVERALL RANKING - OPEN BOY"). Empty runs are clearly formatted with a visual dash (`-`), and elimination thresholds feature a professional double-border separator.
* **Dynamic Run Limits:** Tailor the contest format to your needs. Before going live, configure the maximum number of runs (2 or 3) for the active phase. The Public Score Board and the Excel/PDF exports will automatically adapt their layout and columns to match the selected format.
* **Asynchronous Database Concurrency**: The backend utilizes thread-safe SQLite transactions (`check_same_thread=False` and strict `ON CONFLICT DO UPDATE` statements) to ensure that background operations like the "Quick Edit" safely save individual judge scores without crashing the WebSocket broadcasting loop.

---

## 📐 Core Algorithm Logic

### Leaderboard Sorting & Start Order
To prevent empty or messy leaderboards at the start of a phase, the backend uses a multi-level SQL sorting rule:
1.  **Best Score** (Descending)
2.  **Heat / Pool Name** (Ascending - if scores are tied at 0.0)
3.  **Start Order** (Ascending)
*Result: At the start of a phase, the public screen displays the leaderboard in the exact chronological order skaters will drop in.*

### DNS (Did Not Start) Logic
Skaters marked as **DNS** receive a `-1.0` score. In the system, non-participants remain at `0.0` (provisional). Because the scoring scale is `0.0` to `100.0`, DNS skaters logically sink to the absolute bottom of the database ranking and are flagged with a red badge.

---

## 📸 Interface Tour & Screenshots

### 1. Control Room (Organizer Dashboard)
**Phase 1: Event Setup & Enrollment**
The setup phase allows the organizer to create events, configure the number of judges, and enroll skaters manually or via Excel.
* ![Control Room Phase 1](doc/ControlRoom_Phase1.png)
* ![Control Room Phase 1a](doc/ControlRoom_Phase1_a.png)
* ![Control Room Phase 1b](doc/ControlRoom_Phase1_b.png)
* ![Skater Enrollment](doc/ControlRoom_Phase1_Skaters_enroll.png)
* ![Heat generation](doc/ControlRoom_Phase1_Heats_autogen.png)

**Phase 2: Live Competition Control**
The live dashboard controls the flow of the contest, pushing states to the judges and the public screen.
* ![Live Start](doc/ControlRoom_Phase2_live_start.png)
* ![Run in Progress](doc/ControlRoom_Phase2_run_in_progress.png)
* ![Voting Started](doc/ControlRoom_Phase2_voting_start.png)
* ![Manual Entry Backup](doc/ControlRoom_Phase2_voting_manual_entry.png)
* ![Voting Ended](doc/ControlRoom_Phase2_voting_end.png)
* ![Note History](doc/Notes_history.png)

### 2. Judge Pad (Tablets)
A distraction-free, dark-themed interface for the judges to evaluate skaters efficiently.
* ![Select Chair](doc/Judge_pad_select_chair.png)
* ![Connected](doc/Judge_pad_connected.png)
* ![Run in Progress](doc/Judge_pad_run_in_progress.png)
* ![Voting Interface](doc/Judge_pad_voting.png)
* ![Vote Submission](doc/On_judge1_vote_submission.png)

### 3. Public Score Board
A responsive, high-contrast display designed for projectors and LED walls.
* ![Waiting for Event](doc/leaderboard_waiting.png)
* ![Run in Progress](doc/leaderboard_run_in_progress.png)
* ![Voting Start](doc/leaderboard_voting_start.png)
* ![Voting Progress](doc/leaderboard_voting_2-3.png)
* ![Voting End & Leaderboard Update](doc/leaderboard_voting_end_and_leaderboard.png)
* ![Podium](doc/leaderboard_podium.png)

---

## 🏗️ Tech Stack

* **Backend**: Python 3, FastAPI, SQLite, Uvicorn, WebSockets, FPDF2 (PDF Generation).
* **Frontend**: Vue.js 3 (Composition API), Vite, HTML5, CSS3.
* **Deployment**: The Vue.js application is compiled into static files and served directly by the FastAPI backend on a single port.

---

## 🚀 Installation & Setup

### Prerequisites
* **Node.js** & **npm** (for the frontend build)
* **Python 3.9+** (for the backend server)

### Step 1: Build the Frontend
Navigate to the frontend directory, install dependencies, and build the static files.
```bash
cd frontend
npm install
npm run build
```
Note: This will automatically generate the index.html and assets in the backend/static/ directory.

### Step 2: Setup the Backend
From the project root directory, install the required Python packages (`fastapi`, `uvicorn`, `openpyxl`, `python-multipart`, `fpdf2`, `qrcode[pil]`):

```bash
pip install -r requirements.txt
# Or install via pyproject.toml:
pip install -e .
```

## 🔄 Updating the Application
To fetch the latest features and ensure your local environment is fully synchronized, double-click:

```DOS
update_skate_contest.bat
```

This automated script performs a complete, safe CI/CD sequence:
1. Pulls the latest code from the Git repository.
2. Builds the updated Vue.js frontend interface.
3. Installs any new Python backend dependencies.
4. Protects your Data: It compares the logical database schema (`PRAGMA table_info`) with your existing `skate_contest.db`. When structural changes are detected, it creates a non-colliding safety backup copy (e.g., `skate_contest_v1.3.1.db`), applies additive column migrations in-place to preserve all existing competitions, and only resets the database if an incompatible schema change occurs!

## 🏁 Running the Application


To start the system, you can use the provided batch script if you are on Windows:
```dos
start_skate_contest.bat
```

(Alternatively, run uvicorn main:app --host 0.0.0.0 --port 8000 from the backend directory).

Once the server is running, access the interfaces via any web browser on the same network:
- Control Room (Regie): http://localhost:8000/
- Public Score Board: http://localhost:8000/#/board
- Judge Tablets: http://localhost:8000/#/judge

## ⚙️ Usage Guide (Running a Contest)
### Step 1: Preparation & Import
1. Launch the server using start_skate_contest.bat.
2. Open the Control Room (http://localhost:8000).
3. Create the event with an event name
   4. upload the event logo,
   5. and import the skater registration Excel file.

### Step 2: The Sandbox (Heats Creation)
1. Select your category and the Qualifications phase.
2. Create your Heats (e.g., "Heat 1", "Heat 2").
3. Assign your skaters from the orange Unassigned Skaters pool into their respective heats.
4. Optional: Click Print Start List to export the running order to PDF for the participants.

### Step 3: Going Live
1. Click GO LIVE.
2. Click Call next to the first skater on the list.
3. Once their run is over, click 1. Open Voting. Judges score on their tablets. Once the last judge submits, the final average is calculated and saved.
4. Correction: Use the ✏️ icon in the leaderboard to fix a score silently, or 🔄 Re-Call if the skater is still on screen.
5. Repeat for all skaters in the phase.

### Step 4: Closing the Phase & Qualifying
1. Click ⏹️ EXIT LIVE.
2. Click Print Ranking (PDF) or 📥 Export Results (Excel) to archive the official Qualifications results.
3. In the green Auto-Generate Next Phase box, set it to Semi-Final, define the Top N to qualify (e.g., 16), and the number of target pools (e.g., 4).
4. Click ⚡ Generate. The system calculates the cut, reverses the start order, and builds the semi-final heats.
5. Click GO LIVE again, switch the view to Semi-Final, and call your first skater!

### End of Contest
Click the 🏆 SHOW PODIUM (END CONTEST) button in the Control Room to switch the public Score Board to a celebratory fullscreen display of the Top 3 skaters.

### Archiving & Cleaning Up Competitions
From the main setup screen (before loading an event), click **🗂️ Manage Competitions** to filter by status or keyword, archive past official contests to keep them protected and out of the main dropdown, or select and permanently delete old test competitions (including their skaters, scores, logos, and exported files).

## 🧪 Running Tests

The backend includes a self-contained `unittest` suite (37 tests) and an end-to-end integration test script, covering:
* Score calculation rules (3-judge average, 5-judge drop high/low, validation errors)
* SQLite schema initialization, idempotent additive migrations, unique constraints, and cascade deletes
* Competition listing with counts, archiving/unarchiving, archive deletion protection, and batch cleanup (DB + generated files)
* HelloAsso 2-column & legacy 1-column Excel import, gender separation, payer exclusion, cancelled row filtering, and emoji sanitization
* Pool assignment, auto-qualification heat balancing, phase rankings, next-phase cut/reverse order, global ranking, and score overrides
* Multi-mode Excel exports, Unicode/fallback PDF generation, and FastAPI endpoint handlers

Run the full unit test suite from the repository root:
```bash
python -m unittest discover -s backend/tests -t backend -v
```

Run the backend integration test script:
```bash
# Linux / macOS
PYTHONPATH=backend python backend/test_backend.py

# Windows PowerShell
$env:PYTHONPATH = "backend"; python backend/test_backend.py
```

## 🛠️ Project Structure
```Plaintext
.
├── backend/
│   ├── main.py                  # FastAPI server, API Endpoints & WebSocket Logic
│   ├── db_manager.py            # SQLite schema initialization (anchored DB path)
│   ├── competition_manager.py   # Complex SQL queries, ranking math, Excel/PDF engine
│   ├── score_calculator.py      # Judge score averaging (3 or 5 judges)
│   ├── test_backend.py          # End-to-end backend integration test script
│   ├── tests/                   # Backend unittest suite (37 unit tests)
│   ├── skate_contest.db         # Auto-generated relational SQLite database
│   ├── uploads/                 # Secure directory for Event Logos
│   └── static/                  # Production folder serving the compiled Frontend
├── frontend/
│   ├── index.html               # Vite entry point
│   ├── package.json             # Node dependencies (Vue.js, Vite)
│   └── src/
│       ├── main.js              # Vue app initialization & Router config
│       └── views/
│           ├── ControlRoom.vue  # Organizer Dashboard 
│           ├── JudgePad.vue     # Judge Tablet 
│           └── ScoreBoard.vue   # Public Display
├── pyproject.toml               # Python project metadata & dependencies
├── requirements.txt             # Python dependencies list
├── start_skate_contest.bat      # Windows automated startup script
├── update_skate_contest.bat     # 1-click Update & Deployment script
└── update.py                    # Update logic (Git, Build, DB Schema check)
```

## ⚠️ Troubleshooting
- **"Call" buttons stuck on gray (Inactive)?**
This means a previous run was left open or interrupted. Simply click ⏹️ EXIT LIVE. The system will trigger the cancel_voting procedure, flush the server's memory, and unlock all buttons.

- **Visual changes not applying?**
If you edit the Vue interface, run npm run build in the frontend folder to update the static files, then hard-refresh your browser (Ctrl + F5).

- **Backend code modifications not applying?**
Any change to Python files (main.py or competition_manager.py) requires a hard restart of the command prompt server (close the black window and rerun the .bat file).

## 🐛 Known Issues

* **Ghost Leaderboard on Event Close**: If the organizer clicks the **"⬅️ New / Switch Event"** button while the Control Room is *not* in an active Live session, the browser may fail to establish the emergency WebSocket connection required to wipe the remote screens. As a result, the Public Score Board and Judge Tablets might continue displaying the previous event's leaderboard. 
  * *Workaround*: This is purely a visual artifact. As soon as the organizer configures the new competition and clicks **"GO LIVE"**, the system will forcefully synchronize and overwrite all screens with the correct, fresh data.
