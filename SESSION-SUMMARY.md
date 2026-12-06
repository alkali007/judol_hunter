# SESSION SUMMARY — 2026-12-06

Submission **SUB-9DEBD158** · seed `muliabosdaftar.com` · category `judol`
Team: *Tim ahlilnya ke jepang jadi berdua* · `found_at` 2026-12-06T18:12:48+07:00
CI run / artifact: `47665417304` (`submission-47665417304`)

Handoff record for the session that adopted the CI artifact, verified it,
repaired it, and prepared the takedown packet. The local working copy is
disposable by design: everything needed is in **this file** plus the CI run.

---

## TL;DR

| # | Finding | Status |
|---|---------|--------|
| 1 | All 8 `evidence_page` values pointed **one page too early** | **fixed** in `claims.json` (`validate` → OK) |
| 2 | Payment rail labelled `ACT_AD` (5-pt JURI "iklan/app di-remove") for what is only an abuse *e-mail* | **fixed** in `app/report.py` |
| 3 | Working copy was 21 files / **19.6 MB** of `git add -A` bait for a public repo | **fixed** in `.gitignore` (now 36 KB) |
| 4 | `dossier.pdf` p.2–3 still embeds the *old* page numbers | **open** — cannot re-render, §5 |
| 5 | `cloudflare` flag contradicts itself between artifacts | **open** — §6 |
| 6 | 13 orphan `chromedriver` processes + unsigned 20 MB binary from *another* project | **untouched** — user's call, §7 |

---

## 1. Submission state

- **Dossier:** `dossier.pdf`, 11 pages, 3.06 MB, **text layer present on all 11 pages**
  (95–701 chars/page) — meets the "wajib ada text layer" rule.
- **Capture provenance:** `browser.json` records `/home/runner/work/judol_hunter/…`
  paths, i.e. the capture ran in GitHub Actions, not on the operator's laptop.
  `raw/capture.har` 13.8 MB, `raw/screenshot.png` 2.04 MB.
- **Identity intact:** `submission_id` `SUB-9DEBD158`, team, category, `contact`
  carried over from the upload — an evidence update therefore matches the
  submission already on imphnen.dev.
- **Local score (claims only): `raw=12 effective=12` (cap 20 not reached).**
  `python -m app score --claims submissions/muliabosdaftar.com/claims.json`
  counts only the 8 claimed items: `EVID_BASIC 1`, `EVID_ACTIVE 1`,
  `EVID_FINGERPRINT 1`, `EVID_KEYWORD 1`, `KLASTER_SIG1 1`, `KLASTER_SIG2 2`,
  `ADS_STORE 3`, `LEGAL_CLAIM 2`. This is a **floor**: it excludes anything the
  dossier shows but never claimed (`LINK_ALT`, `PAY_*`, `ADS_NETWORK`,
  `ADS_REDIRECT`, `KLASTER_3`) and every `ACT_*` item. The artifact ships no
  `evidence.json`, so the full evidence-side score cannot be recomputed locally.
- The `SELFCHECK: PASS (raw=29, effective=20)` produced this session refers to the
  **reference example** `contoh-slot123.xyz`, **not** to this seed — do not quote it
  as this submission's score.


## 2. Recovering the packet after the local folder is deleted

The files you must actually **send** exist only in the artifact:

| File | Size | Needed for |
|---|---|---|
| `dossier.pdf` | 2.99 MB | portal upload + every attachment |
| `takedown/email_abuse_registrar.eml` | 6.79 MB | registrar report (dossier + screenshot pre-attached) |
| `takedown/email_payment_gateway.eml` | 6.79 MB | payment-host report (same attachments) |
| `raw/screenshot.png` | 2.04 MB | the visible proof inside both `.eml` |
| `raw/capture.har` | 13.8 MB | only if a desk asks — send a Drive link, too big to attach |

**Re-download:** repo `alkali007/judol_hunter` → **Actions** → run **`47665417304`**
→ *Artifacts* → `submission-47665417304` → unpack to
`submissions/submission-47665417304/muliabosdaftar.com`.

Then reproduce the repair **offline** (no network, guard allows it):

```powershell
python -m app repair --seed muliabosdaftar.com     # re-measures pages from the rendered PDF
python -m app validate --seed muliabosdaftar.com   # expect: OK: no issues found.
```

`repair` needs the rendered `dossier.pdf` to measure, so re-download **first**; on an
empty workspace it has nothing to measure.

### Hard deadline for any evidence update

`found_at` is `2026-12-06T18:12:48+07:00` and the rule is *within 24 h of submit*, so
the window closes **2026-12-07 18:12 WIB**. Evidence may be updated at most **5×**.

---

## 3. Takedown rails — send in this order

| # | Rail | Where | Source file | Record as |
|---|------|-------|-------------|-----------|
| 1 | Komdigi | https://aduankonten.id | `takedown/form_komdigi.md` (fields pre-filled) | `ACT_ADUAN` |
| 2 | TrustPositif | https://trustpositif.kominfo.go.id | `takedown/form_trustpositif.md` | `ACT_ADUAN` |
| 3 | Registrar | `abuse@namecheap.com` | `takedown/email_abuse_registrar.eml` | `ACT_TICKET` |
| 4 | Payment host (`aksesbayar.com`) | `abuse-tracker@hostinger.com` | `takedown/email_payment_gateway.eml` | `ACT_TICKET` |
| 5 | Cloudflare | — **skip** | `form_cloudflare.md` | — |

Caveats that decide whether a rail is worth sending:

- **Skip Cloudflare.** `browser.json` has `cloudflare: false` — no challenge, and
  `45.194.53.52` is not a Cloudflare edge, so the site is *not proxied*. CF only
  delegates NS here and will answer "not our content". The **registrar** is the rail
  that can actually pull the domain.
- **Verify the Hostinger address.** `abuse-tracker@hostinger.com` looks like a scraped
  whois field; the canonical address is `abuse@hostinger.com`. Safest: put both in
  To/Cc — a wrong recipient costs nothing, a missing one costs the rail.
- Each `.eml` already carries `dossier.pdf` + `screenshot.png` (6.79 MB total), under
  Gmail's 25 MB limit — send as-is, do not re-attach.
- **Never record `ACT_AD`** for any of these. `ACT_AD` is JURI-scored as *iklan dicabut /
  app di-remove* (a completed removal). These four are submissions/tickets.
  `ACT_AD` only becomes true if an ad or APK is actually pulled.

## 4. Recording the reference numbers

Run these **before deleting the workspace** (the command writes into
`submissions/<seed>/`), and immediately after each submission is accepted:

```powershell
python -m app takedown --seed muliabosdaftar.com --record ACT_ADUAN --ref <nomor_aduan> --note komdigi
python -m app takedown --seed muliabosdaftar.com --record ACT_ADUAN --ref <nomor_trustpositif> --note trustpositif
python -m app takedown --seed muliabosdaftar.com --record ACT_TICKET --ref <namecheap_ticket> --note registrar
python -m app takedown --seed muliabosdaftar.com --record ACT_TICKET --ref <hostinger_ticket> --note payment
```

`--record` is offline and unrestricted by the safety guard; it appends to the
git-tracked `REPORT_LOG.md`. **Manual fallback** if the workspace is already gone —
append the same rows to `REPORT_LOG.md` by hand in its existing format, and keep the
`item_code` → `ref_id` pairing exact: the scorer matches on both.

Scoring shape of these items: `ACT_ADUAN` / `ACT_TICKET` are `[SEMI]`, 3 points each,
capped, and they are *not* substitutes for `ACT_AD`.

---

## 5. The dossier / claims mismatch (open)

`repair` rewrote all 8 pointers, and `validate` is clean:

| item_code | was | now |
|---|---|---|
| `EVID_BASIC` | 3 | **4** |
| `EVID_ACTIVE` | 3 | **4** |
| `EVID_FINGERPRINT` | 3 | **4** |
| `EVID_KEYWORD` | 5 | **6** |
| `KLASTER_SIG1` | 6 | **7** |
| `KLASTER_SIG2` | 6 | **7** |
| `LEGAL_CLAIM` | 7 | **8** |
| `ADS_STORE` | 8 | **9** |

Cause: the verbatim `claims.json` block in the dossier spilled onto page 3, shifting
every section down one page — the documented "verbatim block" zero-cause in
`app/dossier/measure.py`.

**Why the PDF cannot be re-rendered:** `app/takedown.py::finalize` deliberately refuses
when `evidence.json` is missing (returns 3, "an empty rebuild must never replace a good
dossier") — and this artifact contains no `evidence.json`. `--finalize --recapture`
would work but means visiting a live judol site again.

**Recommendation:** upload the corrected `claims.json` (validation-clean, Appendix A)
**paired with the existing PDF**. The *scored* thing — "`evidence_page`: nomor halaman
PDF" — is then correct. The PDF's own p.2–3 copy block still shows the old numbers; that
page is not scored, and re-crawling a live gambling site to fix cosmetics is the worse
trade. If the portal rejects a claims-only update, the alternative is a fresh CI
`run --seed muliabosdaftar.com --browser` (new `evidence.json`) followed by
`--finalize`.

---

## 6. Open code defects found but not fixed

1. **`--finalize` is unreachable in practice.** It is (a) blocked locally by
   `_may_touch_target()`, (b) **not exposed** as an input in
   `.github/workflows/collect.yml` (`task: takedown` never passes `--finalize`), and
   (c) refuses without `evidence.json`. Suggested fix: add a boolean `finalize` input
   and append `--finalize` to the kit args, plus a `--no-crawl` rebuild path.
2. **`cloudflare` flag disagrees across artifacts:** `browser.json` → `false`,
   `actions_recipients.json` → `true` (and a CF rail exists in `plan.json`).
   The two are derived differently (live probe vs RDAP/NS), so one consumer is wrong.
   Naming from NS delegation is not the same as "proxied"; the probe should win.
3. **`actions_packet.md` line 18 told the operator to record `ACT_AD`** for the
   payment rail. Fixed at the source (`app/report.py`), but any packet already
   generated from the old code still carries the misleading line — this artifact's
   `actions_recipients.json` does.

## 7. Safety and hygiene record

**Rule honoured:** the machine never touched the target. Evidence that the capture is
remote: `browser.json` inside the artifact records `/home/runner/work/judol_hunter/…`
paths, i.e. GitHub Actions. The `_may_touch_target()` guard in `app/cli.py` was never
bypassed, and `JUDOL_ALLOW_LOCAL_NET` was never set.

Wording that is defensible: *"no residual exposure from this work remains on the
machine"* — **not** "the machine is clean". A corporate laptop (Defender
`AMServiceEnabled=False` / `RealTimeProtectionEnabled=False`, CrowdStrike in HKLM Run)
offers no telemetry to prove a negative.

Sweep performed earlier this session:

- Persistence: Run keys / Startup / Scheduled Tasks / WMI — clean.
- `hosts` file: only Docker entries. No proxy or WPAD hijack, corporate DNS intact.
- No new browser extensions, no dropped executables.
- **Deleted real leftovers** from the earlier local Playwright attempt:
  `%TEMP%\playwright_chromiumdev_profile-0nTalD` (5.74 MB) and `-Hl7x1B` (8.09 MB) —
  each held `Cookies`, `Login Data`, `History`; both `History` SQLite `urls` tables had
  **0 rows** (verified before deletion). Plus 2× `playwright-artifacts-*`, and scratch
  files under `%TEMP%\opencode\` that contained the target domain in clear text.
- This session's own audit scripts (`hist_audit.py`, `check_pages.py`,
  `verify_sub.py`) are deleted; the working copy's 19.6 MB stays untracked (§8).
- **Left alone, not ours:** 13 orphaned `undetected_chromedriver` / `chromedriver`
  processes and `%APPDATA%\undetected_chromedriver\undetected_chromedriver.exe`
  (20 MB, `NotSigned`, SHA256 `84867A89A8EB25686F0F9955AF672E60B785E9F6CB8577DC4933B57BC230CEF0`)
  — from another project. Remove with:
  `Get-Process undetected_chromedriver,chromedriver -EA SilentlyContinue | Stop-Process -Force`

---

## 8. Changes committed this session

| File | Change | Why |
|---|---|---|
| `app/report.py` | payment-gateway rail `ACT_AD` → `ACT_TICKET` + explanatory comment | an abuse e-mail is a ticket, not a completed removal; `ACT_AD` would be a false 5-pt claim. Aligns with `takedown.plan` |
| `.gitignore` | ignore `submissions/**/*.pdf`, `*.eml`, `*.bak`, `upload/`, `upload-prev/` | the adopted working copy was **21 files / 19.6 MB** that `git add -A` would have pushed to a public repo (two 7 MB `.eml`, two 3 MB PDFs). After the rule: **36 KB** of small JSON/MD |

Verified after the edit: `python -m py_compile app/report.py` → exit 0;
`python -m app selfcheck` → **PASS**; `ACT_AD` now survives only on the `ad_network`
and `app_store` rails, where it is correct.

`submissions/muliabosdaftar.com/` (the repaired working copy) is **intentionally left
uncommitted** — only its small JSON/MD would be addable, and the authoritative content
is reproduced in Appendix A and by the CI artifact.

---

## 9. Verification log

```
python -m app validate --seed muliabosdaftar.com
  BEFORE repair : 8 × [ERROR]  "<code>: cited page N has no evidence row; appears on page(s) [...]"
  AFTER  repair : OK: no issues found.            (exit 0)

python -m app repair --seed muliabosdaftar.com
  backup: submissions\muliabosdaftar.com\claims.json.bak
  EVID_BASIC 3->4   EVID_ACTIVE 3->4   EVID_FINGERPRINT 3->4   EVID_KEYWORD 5->6
  KLASTER_SIG1 6->7 KLASTER_SIG2 6->7  ADS_STORE 8->9          LEGAL_CLAIM 7->8
  updated upload copy: submissions\muliabosdaftar.com\upload\claims.json
  == re-check ==  OK: no issues found.            (exit 0)

python -m app score --claims submissions\muliabosdaftar.com\claims.json
  raw=12 effective=12 (cap 20)

python -m app selfcheck
  SELFCHECK: PASS (raw=29, effective=20)   <- reference example, not this seed

python -m py_compile app\report.py
  exit=0

git status -uall  (before .gitignore fix) : 21 untracked files / 19.6 MB under submissions/
git status -uall  (after  .gitignore fix) : 15 untracked files / 0.036 MB
```

Dossier integrity check (earlier this session): 11 pages, text layer on every page
(95–701 chars), 3.06 MB — passes the "wajib ada text layer" requirement.

---

## Appendix A — corrected `claims.json` (verbatim, `validate` → OK)

Paste this over `submissions/muliabosdaftar.com/claims.json` **and**
`submissions/muliabosdaftar.com/upload/claims.json` if the workspace was deleted, or
upload `upload/claims.json` as the evidence update.

```json
{
  "submission_id": "SUB-9DEBD158",
  "team": "Tim ahlilnya ke jepang jadi berdua",
  "seed_domain": "muliabosdaftar.com",
  "category_claim": "judol",
  "found_at": "2026-12-06T18:12:48.608959+07:00",
  "claims": [
    { "item_code": "EVID_BASIC",       "evidence_page": 4 },
    { "item_code": "EVID_ACTIVE",      "evidence_page": 4 },
    { "item_code": "EVID_FINGERPRINT", "evidence_page": 4 },
    { "item_code": "EVID_KEYWORD",     "evidence_page": 6 },
    { "item_code": "KLASTER_SIG1",     "evidence_page": 7 },
    { "item_code": "KLASTER_SIG2",     "evidence_page": 7 },
    { "item_code": "ADS_STORE",        "evidence_page": 9 },
    { "item_code": "LEGAL_CLAIM",      "evidence_page": 8 }
  ],
  "cluster_claim": ["rtpmuliabos.com"],
  "tools_used": [
    "Playwright (Chrome headless)",
    "httpx",
    "crt.sh",
    "urlscan.io"
  ],
  "ai_used": [
    "deepseek/deepseek-v4.1-flash:uncensored via Netra (api.netraruntime.com)"
  ],
  "contact": "ridhafatony21@gmail.com"
}
```

Keep `submission_id` and `found_at` **unchanged** — an evidence update must match the
submission already on imphnen.dev, and `found_at` starts the 24 h clock.

---

## Appendix B — the next 24 hours, in order

1. Send the four rails (§3); skip Cloudflare.
2. Record each ref immediately (§4) — before deleting this folder.
3. Within the 24 h window, upload the corrected `claims.json` (§5) if the portal still
   accepts updates; otherwise leave it and stand behind the PDF.
4. `git add -A && git commit -m "…" && git push` (now safe: 36 KB, see §8) so
   `REPORT_LOG.md` survives.
5. Watch e-mail/WhatsApp through **14 Dec**. Appeal only on **item reason codes**,
   within 2×24 h of the result.




