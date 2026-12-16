# Hook Brief

Daily tech + world email with hooks. RSS feeds + Gmail newsletters -> Groq -> Gmail.

1. `cp .env.example .env` and fill it in
2. `pip install -r requirements.txt`
3. `python main.py --dry-run` -> open `data/preview_<date>.html`
4. `python main.py` sends it

Schedule: GitHub Actions (`.github/workflows/daily_brief.yml`). Add repo secrets
`GROQ_API_KEY`, `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECIPIENT`; optional variable `NEWSLETTER_LABEL`.
Newsletters: Gmail filter -> label `brief-inbox`, IMAP enabled.
