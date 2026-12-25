# CV Tool

Import your CV, see how well it fits a job, and make a version of it for each job you apply to.

## What it does
- **My CV:** import a Word or PDF CV, or fill in a form
- **Job match:** an honest answer on how well your CV fits a job spec, checked by an AI model on Azure
- **Tailoring:** a copy of your CV for one job, in four layouts, as Word or PDF. The AI can only reword and reorder, and the page points out anything your CV never said
- **My applications:** track each job as applied, hired or rejected
- **Teammate reviews:** star ratings from people you worked with, who confirm their work email first
- **Employer reviews:** from people who confirmed a work email there, with or without their name

## Built with
Python, Flask, SQLite, Azure OpenAI, and plain HTML, CSS and JavaScript.

## Run it on your computer
```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```
Then open http://127.0.0.1:5000. Copy `.env.example` to `.env` and fill it in to use the AI and send emails.
Without it, the app uses a simple word check and shows sign-up codes in the terminal.

## Which file does what
| File | Job |
|---|---|
| `app.py` | CV, job match, tailoring and application pages |
| `account_pages.py`, `accounts.py` | Signing up, logging in, and each person's CV |
| `cv_import.py`, `cv_export.py` | Reading CVs, and making Word and PDF files |
| `ai_match.py`, `ai_tailor.py`, `azure_ai.py` | The AI parts |
| `job_match.py` | The simple word check, and the verdict |
| `applications.py` | The list of jobs |
| `team_pages.py`, `teammates.py` | Teammate reviews |
| `employer_pages.py`, `reviews.py`, `work_email.py` | Employer reviews |
| `codes.py` | Six-digit email codes |
| `database.py`, `storage.py`, `settings.py` | Data, where it's kept, and private settings |
