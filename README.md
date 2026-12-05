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
python -m app validate --seed <domain>
python -m app score --claims submissions/<domain>/claims.json
```

## Otomasi (GitHub Actions)

Workflow: `.github/workflows/collect.yml`.

- **push / pull_request** → hanya *lint + selfcheck* (tanpa secret).
- **workflow_dispatch** (manual, dari tab Actions) → jalankan pipeline untuk
  satu `seed` yang diisi saat trigger.
- Set `NETRA_API_KEY` di **Settings → Secrets and variables → Actions**.
  Jangan pernah commit key.

> **Privasi:** di repo publik, **artifact workflow bisa diunduh siapa saja**.
> Workflow hanya mengunggah deliverable (`claims.json`, `dossier.pdf`) dan
> mewajibkan data sudah diredaksi. Halaman mentah ada di
> `submissions/**/raw/` dan di-`.gitignore`.

## Catatan

Jangan commit kredensial / API key. Lihat `.gitignore`.
