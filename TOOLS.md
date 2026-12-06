# Daftar tools + versi (kewajiban Top 20)

Diambil dari lingkungan tempat `SUB-9DEBD158` dibuat/di-render
(`python -m pip freeze`), bukan perkiraan. Perbarui bila versi berbeda.

## Runtime & browser

| Tool | Versi | Dipakai untuk |
| --- | --- | --- |
| Python | 3.14.5 | runtime pipeline |
| Google Chrome (channel `chrome`) | 158.0.8127.108 | capture nyata: Turnstile, redirect ter-cloak, HAR, screenshot |
| Node.js | v24.14.0 | runner Playwright |

## Library (versi persis)

| Paket | Versi | Dipakai untuk |
| --- | --- | --- |
| playwright | 1.65.3 | kendali Chrome, HAR, screenshot |
| httpx | 0.28.1 | crawler statis + probe header HTTP |
| httpcore | 1.0.9 | transport httpx |
| certifi | 2026.7.22 | CA bundle httpx |
| idna | 3.19 | normalisasi domain |
| pypdf | 6.14.2 | text layer PDF → verifikasi `evidence_page` |
| reportlab | 5.0.0 | render dossier PDF |
| pydantic | 2.13.5 | skema `claims.json` |
| python-dotenv | 1.2.2 | konfigurasi `.env` |
| pillow | 12.2.0 | decode screenshot; gambar korup dilewati, bukan fatal |

Modul stdlib yang dipakai langsung: `ssl` (handshake TLS sendiri),
`socket` (DNS/IP), `json`, `argparse`, `hashlib` (SHA-256 sertifikat),
`smtplib` tidak dipakai (email dibuat sebagai `.eml`), `zipfile` tidak dipakai.

## Model AI

- `deepseek/deepseek-v4.1-flash:uncensored` via Netra (`https://api.netraruntime.com/v1`,
  kompatibel OpenAI) — dicantumkan di `ai_used` sesuai kontrak lomba.
- **Pemakaian oleh pipeline: 0 panggilan.** `submissions/<seed>/ai_usage.jsonl`
  kosong; seluruh collector deterministik. Kalau tim memakai model ini di luar
  pipeline (mis. saat menulis kode atau analisis), sebutkan di sini:
  `TODO: uraikan pemakaian manual di luar pipeline, beserta tanggalnya`.

## Layanan publik yang dihubungi runtime

| Layanan | Untuk apa |
| --- | --- |
| Situs target itu sendiri (HTTP + TLS) | bukti utama (halaman publik saja) |
| `rdap.org` | kontak abuse registrar/hosting (`ACT_*`) |
| `imphnen.dev` | submit/update submission (manual, bukan otomatis) |

Tidak dipakai: `crt.sh`, `urlscan.io`, Google Ads Transparency, Meta Ad Library,
API Komdigi/TrustPositif (pelaporan dilakukan manual lewat formulir web).
