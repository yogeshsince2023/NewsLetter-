# Hook Brief

Daily AI, hardware, software and science email. RSS feeds + Gmail newsletters -> Groq -> Gmail.

Open [the signup page](docs/index.html) or [the sample issue](docs/sample.html)
locally without credentials. Run `python sample.py` to regenerate the ten-story highlights edition from the email
template. It uses local NASA and Google DeepMind images credited in the issue. Daily issues use RSS
photos or article metadata from configured publishers when available. After changing [the email template](templates/email.html.j2), use a dry
run to preview the current version. Dry runs omit recipient-specific links.

1. `cp .env.example .env` and fill it in
2. `pip install -r requirements.txt`
3. `python main.py --dry-run` -> open `data/preview_<date>.html`
4. `python main.py` sends it

## Photos in GitHub Actions

Groq writes the text. Python checks each featured story’s RSS image, then the
publisher’s social preview metadata if needed. This requires no image API key.
The runner logs how many photos loaded. Dry runs embed them in the local HTML.
Sent emails include inline MIME images shared by the HTML via Content-ID.

Only direct HTTPS JPEG, PNG and WebP images from configured publishers and the CDN
hosts in `src/photos.py` are accepted. Images over 2 MB or 16 megapixels,
smaller than 400 × 180, or unavailable are skipped. The story stays readable
without a photo. Check image reuse permissions before public distribution.

Schedule: GitHub Actions (`.github/workflows/daily_brief.yml`). Add repo secrets
`GROQ_API_KEY`, `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECIPIENT`; optional variable `NEWSLETTER_LABEL`.
Newsletters: Gmail filter -> label `brief-inbox`, IMAP enabled.

## Public subscribers
1. Google Form with two short-answer questions: **Email**, **Action**. Link it to a Sheet.
2. Form -> get a prefilled link to find the entry ids (`entry.111`, `entry.222`). Put the form's `formResponse` URL and the ids in `docs/index.html`.
3. Keep the response sheet private. Publishing it to the web exposes subscriber addresses.
   The current loader expects a directly downloadable CSV with Email and Action columns.
   Set `SUBSCRIBERS_CSV_URL` to a private export endpoint with a secret URL, or leave it
   unset for owner-only delivery.
4. Repo variable `UNSUBSCRIBE_URL` = prefilled form link with `{email}` and Action=`unsubscribe` (see `.env.example`).
5. Repo Settings -> Pages -> deploy from `main` / `docs`. That URL is your signup page.
6. Set `SUBSCRIBE_URL` to the signup page URL for the email footer. Test both form
   actions with your own address before launch. The browser cannot verify whether
   Google Forms accepted a cross-origin submission.

Gmail limit: ~500 mails/day. Beyond that use a real sender (Brevo, Resend).

## Morning delivery

GitHub starts scheduled runs 5-7 hours late on this repo, so the workflow
requests one every hour from 23:47 to 04:47 IST, plus 06:57. Runs that start
outside 06:00-08:29 IST exit at once. The first runner inside the window waits until 07:59 to prepare fresh stories and sends from 08:00.
If every trigger arrives after 08:29 IST, the issue is skipped. Early runs may
use up to 62 minutes of idle runner time. Workflows run one at a time and
check out the latest history so a later trigger skips a successful issue.
The history check depends on the send and subsequent history push succeeding.

An independent Windows Task Scheduler trigger can dispatch the same morning job
at 07:58 IST with an authenticated GitHub CLI on a signed-in machine.

`gh workflow run daily_brief.yml --ref main -f morning=true -f dry_run=false`

Manual runs without the morning option still run immediately. Choose dry run
to test without delivering email. Automatic runs preserve the existing
recipient list. Label incoming newsletters with `brief-inbox` to include them.
