# Gmail GIS job-feed emails

Max gets GIS / geospatial job alerts in Gmail. Those are a high-signal
discovery surface the HTTP APIs never see (Indeed email digests, LinkedIn
alerts, agency newsletters).

## Status

Not wired into the refresh pipeline yet. Needs OAuth against Max’s Gmail
(read-only), which this cloud agent cannot complete without browser consent.

## Planned approach

1. **Google Cloud project** with Gmail API enabled; OAuth client (Desktop or
   Web) with scope `https://www.googleapis.com/auth/gmail.readonly`.
2. Store refresh token as GitHub Actions secret `GMAIL_REFRESH_TOKEN` (plus
   `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET`), or use a service account only
   if Workspace domain-wide delegation is available (personal Gmail cannot).
3. Pipeline module `pipeline/src/gisjobs/gmailfeeds.py`:
   - Query: `newer_than:7d (subject:(GIS OR geospatial OR "job alert") OR from:(indeed.com OR linkedin.com OR governmentjobs.com))`
   - Parse message HTML/text for job title + apply URL
   - Emit `Candidate` rows with `ats_vendor="gmail"` and inline payload
   - Gate with `is_relevant` / `data_title_lacks_geo` like other sources
4. Doctor line: `Gmail feeds configured / NOT SET`.

## Until then

- Forward high-value alerts into a dedicated label and paste URLs into the
  apply queue manually, or
- Prefer Firecrawl `site:indeed.com` / `site:linkedin.com/jobs` queries
  (already in `config.SITE_SCOPED_QUERIES`) once `FIRECRAWL_API_KEY` is set.

## One-time auth sketch (local)

```bash
# After creating OAuth desktop credentials JSON:
pip install google-auth-oauthlib google-api-python-client
# Run a tiny script that opens the browser, then print the refresh token.
# Put that token in Actions secrets — never commit it.
```
