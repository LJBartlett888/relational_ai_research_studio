# Relational AI Research Studio — Local edition (V3)

A local Streamlit-based research workspace for dataset screening using **free locally downloaded Ollama models**, with an **optional paid OpenAI API** mode. All run history, labels, human reviews, codebooks and journal entries persist in a local SQLite database.

## Installing (Windows + PyCharm)

1. Unzip this package. The folder holding `app.py` is the application folder.
2. Open that folder in PyCharm. Configure a Python interpreter / `.venv` via Settings → Python → Interpreter. Python 3.11–3.13 is recommended for broad package compatibility; 3.14 may work depending on available wheels.
3. In the PyCharm terminal, change into the directory containing `app.py` (`dir` should show `requirements.txt`).
4. Run `python -m pip install -r requirements.txt`. If the terminal isn't using the interpreter you configured, use `..\.venv\Scripts\python.exe -m pip install -r requirements.txt` when your `.venv` lives in the parent folder (adjust path as needed).
5. Install Ollama separately, then run `ollama pull qwen3:0.6b` once.
6. Launch: `python -m streamlit run app.py --server.address 127.0.0.1`.
7. Open http://127.0.0.1:8501 in your browser. You can close and reopen the browser without losing run history. If the Streamlit process stops, rerun Step 6.

You can also double-click `START_CLASSIFIER.bat` if it can find `python` or a `.venv` in the **same** folder. If not, use the PyCharm terminal command.

## Migrating from V2

This is a new project format. Keep the previous project and copy this V3 folder to a separate location. Open V3 in PyCharm, configure the interpreter and install dependencies. Existing V2 sessions were not persisted, so there is no V2 run database to migrate; import any saved results via your original data workflow. Do not overwrite your V2 files if you need them.

## Workflow

1. **Datasets & Codebooks:** Import an Excel (`.xlsx`) or CSV dataset, map its text/ID/human-label columns, and save an immutable codebook version (TXT/DOCX/text-based PDF or pasted text). A title column may optionally be prepended to the body. The exact uploaded column mapping contributes to dataset identity.
2. **Run classifier:** Select saved dataset/codebook, provider/model, pilot size, researcher's display name and notes. API mode requires manual key entry and authorization confirmation. Starting a run saves results **one post at a time**. If the process is interrupted, reopen and choose Resume for that run, using the same provider/model and a new API key if needed.
3. **Run history:** Reopen saved results and export Excel.
4. **Human-AI review:** Inspect the full post, explanation and verified quotation. Filter disagreements and save adjudication decisions and error categories. Reviews are append-only; each new entry is preserved with attribution.
5. **Compare & evaluate:** Compare predictions against imported human labels and compare two runs. Check that compared datasets and post texts match. This is screening evaluation, not automatically a validated classifier.
6. **Research journal:** Record methodological decisions linked to versions/runs.
7. **Export & backup:** Download individual run results/reviews or a consistent snapshot of your SQLite workspace.

## Storage, privacy, and collaboration

- Local workspace database: `%USERPROFILE%\RelationalAIStudio\research.sqlite3` on Windows (or `$HOME/RelationalAIStudio/research.sqlite3` elsewhere). This is **not** automatically synced with your project folder.
- Ollama runs locally if you select a downloaded model and leave cloud model routing disabled. The app contacts Ollama at `127.0.0.1:11434`.
- OpenAI API mode transmits the codebook and post text to OpenAI and incurs account charges. It sets `store=False` for requests, but that does not guarantee zero data retention. Follow your institution's IRB/data agreements.
- No API keys are deliberately stored. Never insert secrets into codebooks, research notes, Reddit files, or screenshots.
- Start Streamlit with `--server.address 127.0.0.1`. **Do not** expose this version publicly: it has no authentication, authorization, TLS or per-user access management.
- **For Ling and lab mates now:** each teammate can install their own copy of this application and receive approved Excel exports or complete SQLite backups. The app does not merge simultaneous edits or sync live across computers. Keep an agreed-upon source of truth and use secure approved file sharing.
- **For true simultaneous multi-user collaboration later:** deploy a separate authenticated team service with roles and a server-backed database, managed backups, and institutional security review. That cannot be achieved safely by merely changing the Streamlit bind address; a truly free 24/7 hosted service is not guaranteed.

## Limitations / research rigor

- The app screens up to the first N dataset rows; randomized or stratified sampling is not yet implemented.
- It records an `ERROR` for model failures, instead of pretending they were `REVIEW`. Re-running an existing run **does not** retry saved errors; create a new run for retries. A stopped process can resume posts without saved results.
- Exact-agreement and precision/recall use available human labels; human labels are not automatically a gold standard. Human-to-human agreement, held-out data, prevalence and independent adjudication should be part of the study design.
- `REVIEW` is a third label. Report both automatic INCLUDE recall and INCLUDE+REVIEW retention when building a screening policy; the dashboard currently reports the former.
- Prompts are passed to a model, not to a deterministic rule engine; outputs can differ despite similar settings. The model may misinterpret or disregard rules.
- Short evidence quotes are checked to be substrings of the post; missing evidence is blanked, not fabricated.
- Financial caps are **not enforced**; choose small pilots and confirm API project budgets/permissions independently.
- This release is a research prototype. Source code was syntax checked; live Ollama/OpenAI and full Streamlit UI execution have not been verified in the build environment.

## Troubleshooting

- `requirements.txt` not found: use `dir` and `cd` into the folder with `app.py`.
- `python.exe` not found: choose the correct PyCharm interpreter and open a new terminal.
- Ollama unreachable: launch Ollama and run `ollama list`; pull a model and select that model.
- PDF codebook blank: export as searchable text-based PDF or use DOCX/TXT.
- Browser closed: revisit http://127.0.0.1:8501 while Streamlit is running.
