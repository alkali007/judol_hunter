# Hackathon 303: konteks proyek

Folder ini dipakai tim peserta Hackathon 303 (IMPHNEN, 5–6 Desember 2026).
Tujuan: menemukan, memverifikasi, dan mendokumentasikan web ilegal di
Indonesia (judi daring, penipuan, lainnya). Yang dinilai adalah kualitas
bukti, bukan jumlah URL.

## Peta pengetahuan (semua berkas tertaut di sini)

1. `CONTEXT.md` — spesifikasi lengkap: aturan, field `claims.json`, daftar
   `item_code`, cara skor, isi dossier. Muat otomatis lewat `opencode.jsonc`.
2. `reference/contoh-claims.json` + `reference/contoh-submission.pdf`
   (8 halaman) — contoh submission resmi panitia (Tim "Garuda Null", seed
   `contoh-slot123.xyz`). Keduanya SUMBER KEBENARAN untuk format contoh.
3. `reference/deck-technical-meeting.pdf` (6 halaman) — slide technical
   meeting.
4. `reference/playbook-peserta.pdf` (14 halaman) — panduan langkah dari
   daftar/API key sampai update submission.

## Hierarki kebenaran (pakai yang paling atas)

1. Situs imphnen.dev — penilaian sebenarnya.
2. `CONTEXT.md` — aturan tertulis.
3. Untuk contoh submission: `reference/contoh-claims.json` +
   `reference/contoh-submission.pdf` asli mengalahkan salinan yang dikutip
   di `CONTEXT.md`. Jika berbeda, percaya berkas asli dan perbaiki
   salinannya.

## Ringkasan submission

Satu submission = `seed_domain` (satu domain) + `claims.json` + satu dossier
PDF (maks 25 MB, wajib ada text layer). Kirim lewat halaman Submit di
imphnen.dev/hackaton-anti-judol. Item `DEEP_*` (akses `.git`/`.env`/log)
TIDAK diterima — hanya bukti dari halaman publik.

## Akses AI (Netra)

Endpoint `https://api.netraruntime.com/v1` (kompatibel OpenAI), model
`deepseek/deepseek-v4.1-flash:uncensored`, batas 30 req/menit. Pemakaian
wajib tercatat lewat `ai_used` di `claims.json` + ringkasan di bagian
"Metode" dossier.

## Keselamatan (jangan dilanggar)

Jangan pernah menjalankan crawler atau pipeline di mesin lokal. Situs judol
membawa JS berbahaya/malware, dan satu kunjungan dari perangkat pribadi sudah
cukup jadi masalah. Yang menyentuh domain target (`run`, `browse`, `actions`
packet/`--verify`, dan `takedown` kit/`--finalize` karena ia melakukan satu HTTP
pasif + lookup RDAP) **hanya** lewat GitHub Actions (`workflow_dispatch` di
`.github/workflows/collect.yml`, input `task: takedown` untuk kit), lalu hasilnya
diambil dari artifact. Perintah lokal hanya yang tidak menyentuh jaringan:
`init`, `validate`, `score`, `repair`, `harvest` (file lokal), `selfcheck`,
`takedown --record`, `actions --add`, `actions --status`.

`app/cli.py` menegakkan ini: `_may_touch_target()` menolak (exit 3) perintah
berjaringan kecuali `GITHUB_ACTIONS`/`CI` ter-set. Override darurat
`JUDOL_ALLOW_LOCAL_NET=1` tetap memunculkan peringatan.

