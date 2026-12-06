# Google Sites setup (Option A) — step by step

Files in this folder are plain text ready to paste into Google Sites:
- `privacy-page.txt`
- `terms-page.txt`

## Steps

See also: `BRANDING-CHECKLIST.md` for the exact Branding values.

1. <https://sites.google.com> → blank site
2. Set the site name (top left "Enter site name") to **YouTube Agent**
3. The home page already has the app description
4. Right panel → **Pages** → **+** → name it `Privacy` → paste `privacy-page.txt`
5. **Pages** → **+** → name it `Terms` → paste `terms-page.txt`
6. Top right → **Publish**. The dialog asks for a **Web address** — until you type a slug there, the
   `Publish` button stays greyed out. Type a slug, e.g. `deep-explains-legal`. The full URL becomes
   `https://sites.google.com/view/<slug>`.
   **Do not use the word "youtube" (or google, gmail, drive) in the slug** — Google rejects reserved
   brand words with *"The name contains forbidden or reserved words."*
7. **Leave "Request public search engines not to display my site" UNCHECKED.** Tick it and Google cannot
   crawl the page, which breaks the OAuth branding check.
8. Confirm **Who can view my site: Anyone**, then click **Publish**.

## Resulting URLs (example)

```
Home    : https://sites.google.com/view/youtube-agent-deep-explains
Privacy : https://sites.google.com/view/youtube-agent-deep-explains/privacy
Terms   : https://sites.google.com/view/youtube-agent-deep-explains/terms
```

## Branding values

```
Authorised domain : sites.google.com
Home page         : <home URL>
Privacy policy    : <privacy URL>
Terms of service  : <terms URL>
```

Then Audience → **Publish app**.
