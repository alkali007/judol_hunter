# Hackathon 303 — judol_hunter

Repo tim peserta **Hackathon 303** (IMPHNEN, 5–6 Desember 2026). Tujuan:
menemukan, memverifikasi, dan mendokumentasikan web ilegal di Indonesia
(judi daring, penipuan, lainnya). Yang dinilai adalah **kualitas bukti**,
bukan jumlah URL.

## Struktur

- `AGENTS.md` — konteks proyek untuk opencode/model: peta pengetahuan +
  hierarki kebenaran.
- `CONTEXT.md` — spesifikasi lengkap lomba (aturan, `claims.json`,
  `item_code`, cara skor, isi dossier). Dimuat otomatis lewat `opencode.jsonc`.
- `opencode.jsonc` — konfigurasi opencode.
- `reference/` — materi resmi panitia (**jangan diubah**):
  - `contoh-claims.json` + `contoh-submission.pdf` — contoh submission,
    sumber kebenaran untuk format.
  - `deck-technical-meeting.pdf` — slide technical meeting.
  - `playbook-peserta.pdf` — panduan langkah dari daftar sampai update.
- `submissions/<seed_domain>/` — hasil kerja kita: `claims.json` +
  `dossier.pdf` per domain.

## Hierarki kebenaran

1. Situs `imphnen.dev` — penilaian sebenarnya.
2. `CONTEXT.md` — aturan tertulis.
3. `reference/contoh-*` — untuk format contoh submission.

## Ringkasan submission

Satu submission = `seed_domain` (satu domain) + `claims.json` + satu dossier
PDF (maks 25 MB, wajib ada text layer). Kirim lewat halaman Submit di
`imphnen.dev/hackaton-anti-judol`. Item `DEEP_*` (akses `.git`/`.env`/log)
TIDAK diterima — hanya bukti dari halaman publik.

## Menjalankan (lokal)

```bash
pip install -r requirements.txt
python -m app selfcheck                         # sanity: contoh panitia lolos + skor 20
python -m app run --seed <domain> --category judol
python -m app run --seed <domain> --browser --team "Tim X" --contact you@example.com
# -> submissions/<domain>/upload/claims.json + dossier.pdf  (siap upload)
python -m app actions --seed <domain> --generate   # paket laporan abuse + daftar penerima
python -m app actions --seed <domain> --add ACT_ADUAN --ref <nomor> --note "Komdigi"
python -m app actions --seed <domain> --verify     # cek NXDOMAIN/5xx (ACT_NXDOMAIN/ACT_BLOCK)
python -m app takedown --seed <domain> --contact you@example.com  # .eml + form packets + INDEX
python -m app takedown --seed <domain> --record ACT_TICKET --ref <nomor>
python -m app takedown --seed <domain> --finalize  # embed ACT_* lalu perbarui upload/
python -m app browse --url <url>                # buka pakai Chrome asli, ikuti redirect, simpan HAR+screenshot+domains.json
python -m app browse --url <url> --headed       # tampilkan jendela Chrome (Turnstile sering menolak mode headless)
python -m app browse --url <url> --no-solve-cf  # jangan coba lewati challenge Cloudflare (lihat tampilan mentah)
python -m app harvest --html page.html --har capture.har   # daftar domain operator kandidat
python -m app validate --seed <domain>
python -m app score --claims submissions/<domain>/claims.json
```

### Cloudflare ("Just a moment... / Tunggu sebentar...")

Banyak situs judol dilindungi challenge Cloudflare, sehingga crawler statis hanya
mendapat HTTP 403 + halaman tunggu. Mode `--browser` sekarang otomatis:

1. menunggu halaman challenge selesai dimuat,
2. menekan **Tab, Tab** sampai fokus masuk ke checkbox Turnstile,
3. menekan **Space** (lalu Enter) untuk mencentang "Verify you are human",
4. menunggu sampai halaman asli dimuat, baru mengambil bukti.

Kalau challenge tetap tidak tembus, `browser.json` menandai `"cloudflare": true`
(kalau berhasil: `"challenge_solved": true`) dan pipeline menulis peringatan ke
stderr — jangan kirim submission yang isinya hanya halaman tunggu. Coba
`--headed` di mesin lokal (di runner Linux: `xvfb-run python -m app run ...`),
atau jalankan dari IP Indonesia.

### Halaman bukti (`evidence_page`)

`evidence_page` adalah nomor halaman **fisik** PDF dan penentu terbesar skor: kalau
salah, juri AI membaca halaman yang tidak berisi bukti dan item dianggap tidak ada
(salah satu dari tiga penyebab skor 0 di playbook). ReportLab mengalirkan isi
halaman, jadi nomor halaman tidak bisa ditebak dari urutan bagian: pipeline
merender dossier, **membaca PDF hasilnya** (`app/dossier/measure.py`), lalu
merender ulang sampai `claims.json` menunjuk halaman yang benar-benar dipakai.
Blok `claims.json` di halaman 2 dirender sebagai satu blok monospace agar indentasi
tetap sama dan tidak meluber ke halaman berikutnya.

Setelah render, pipeline mencetak
`evidence_page verified against the PDF: EVID_BASIC=hal 3, ...` (atau
`WARNING evidence_page: ...` kalau ada yang tidak cocok). `python -m app validate`
juga memeriksa ulang: setiap `evidence_page` harus memuat baris bukti item tersebut.

## Otomasi (GitHub Actions)

Workflow: `.github/workflows/collect.yml`.

- **push / pull_request** → hanya *lint + selfcheck* (tanpa secret).
- **workflow_dispatch** (manual, dari tab Actions):
  - isi `url` → buka di **Chrome asli** (Playwright), ikuti redirect cloaking,
    simpan HAR + screenshot (`browse`).
  - atau isi `seed` → pipeline otomatis: capture homepage + deposit, jalankan
    semua collector, susun dossier + claims. Opsional isi `team` + `contact`.
    File siap upload ada di artifact: `upload/claims.json` + `upload/dossier.pdf`.
- `ubuntu-latest` sudah punya **Google Chrome**; Playwright memakainya via
  `channel="chrome"` (bukan Chromium bawaan).
- Set `NETRA_API_KEY` di **Settings → Secrets and variables → Actions**.
  Jangan pernah commit key.

> **Privasi:** di repo publik, **artifact workflow bisa diunduh siapa saja**.
> Workflow mengunggah deliverable (`claims.json`, `dossier.pdf`) + hasil
> browser (`browser.json`, `*.har`, `*.png`); pastikan data sudah diredaksi.
> Halaman mentah ada di `submissions/**/raw/` dan di-`.gitignore`.

> **Cloaking/geo:** redirect judol kadang hanya muncul untuk IP Indonesia.
> Runner GitHub ber-IP US, jadi untuk kasus itu jalankan job pada
> **self-hosted runner di VPS Indonesia** (mis. AWS `ap-southeast-3` Jakarta).

## Laporan abuse (ACT_*)

`run` otomatis membuat screenshot (halaman utama + deposit) yang **ikut tertanam di
`dossier.pdf`**, plus `submissions/<domain>/takedown/` (email `.eml` siap kirim +
form packet + `INDEX.md`) dan `actions_packet.md` + `actions_recipients.json`
(penerima: hosting/registrar via RDAP, Cloudflare, Komdigi, TrustPositif,
**payment gateway**, **ad network**, **app store** + template + rencana milestone).

Alur singkat:
1. Kirim aduan ke **Komdigi Aduan Konten** (paling relevan) → simpan nomor aduan.
2. Kirim abuse ke **hosting/registrar** → simpan ticket number.
3. (Untuk 5 poin) aktifkan **2 jalur**: Komdigi + hosting, atau tambah
   **payment gateway suspend** / **iklan dicabut** / **app di-remove** (`ACT_AD`).
4. Catat dengan `actions --add <ITEM_CODE> --ref <nomor>`.
5. Pantau: `actions --seed <domain> --status` (milestone tertinggi + checklist `ACT_FULL`).
6. Situs down = `ACT_NXDOMAIN`; diblokir dari ID = `ACT_BLOCK`.
   (Hanya milestone tindakan tertinggi yang dihitung.)

## Catatan

Jangan commit kredensial / API key. Lihat `.gitignore`.
