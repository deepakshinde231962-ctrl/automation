# Branding → Publish app checklist (live URLs)

Site: https://sites.google.com/view/deep-explains-automation

## Pre-check (do this FIRST)

Open both links in a browser. They must load, not 404:

- https://sites.google.com/view/deep-explains-automation/privacy
- https://sites.google.com/view/deep-explains-automation/terms

If either 404s: Google Sites → Pages → `+` → create `Privacy` and `Terms`, paste the text from
`privacy-page.txt` / `terms-page.txt`, then press **Publish** again (new pages are not live until
re-publishing).

## On the Branding page

1. Scroll to **Authorised domains** → **+ Add domain** → `sites.google.com` → **ADD**
   (must be done first)
2. **Application home page** → `https://sites.google.com/view/deep-explains-automation`
3. **Application privacy policy link** → `https://sites.google.com/view/deep-explains-automation/privacy`
4. **Application Terms of Service link** → `https://sites.google.com/view/deep-explains-automation/terms`
5. Leave **App logo** empty (uploading one forces verification)
6. Click **Save** (bottom of page)

## Then

7. Left sidebar → **Audience**
8. **Publish app** is now enabled → click → **Confirm**
9. Publishing status must read **In production**

## Only after that

Generate a new token. A token minted while the app is still in Testing keeps the 7-day lifetime.
