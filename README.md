# Hook Brief

Daily tech + world email with hooks. RSS feeds + Gmail newsletters -> Groq -> Gmail.

1. `cp .env.example .env` and fill it in
2. `pip install -r requirements.txt`
3. `python main.py --dry-run` -> open `data/preview_<date>.html`
4. `python main.py` sends it

Schedule: GitHub Actions (`.github/workflows/daily_brief.yml`). Add repo secrets
`GROQ_API_KEY`, `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECIPIENT`; optional variable `NEWSLETTER_LABEL`.
Newsletters: Gmail filter -> label `brief-inbox`, IMAP enabled.

## Public subscribers
1. Google Form with two short-answer questions: **Email**, **Action**. Link it to a Sheet.
2. Form -> get a prefilled link to find the entry ids (`entry.111`, `entry.222`). Put the form's `formResponse` URL and the ids in `docs/index.html`.
3. Sheet -> File -> Share -> Publish to web -> the response tab as CSV. Save that URL as secret `SUBSCRIBERS_CSV_URL`.
4. Repo variable `UNSUBSCRIBE_URL` = prefilled form link with `{email}` and Action=`unsubscribe` (see `.env.example`).
5. Repo Settings -> Pages -> deploy from `main` / `docs`. That URL is your signup page.

Gmail limit: ~500 mails/day. Beyond that use a real sender (Brevo, Resend).
