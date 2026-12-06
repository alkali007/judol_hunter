# Hackathon 303 — judol_hunter

Repo tim peserta **Hackathon 303** (IMPHNEN, 5–6 Desember 2026). Tujuan:
menemukan, memverifikasi, dan mendokumentasikan web ilegal di Indonesia
(judi daring, penipuan, lainnya). Yang dinilai adalah **kualitas bukti**,
bukan jumlah URL.

## Status lomba (per 6 Des 2026, malam WIB)

**Submit sudah ditutup.** Situs resmi menyatakan "Submit ditutup Min 6 Des
13.30 WIB. Lewat dari itu tidak diterima", papan skor dibekukan "Min 6 Des
13.30 WIB · belum final", dan **panitia mengaudit 6–14 Des** (pengumuman Sen
14 Des 2026, 00.00 WIB). Jadi tidak ada upload/update baru; sisa pekerjaan:

1. **Audit**: panitia membuka halaman bukti, mengambil ulang domain sendiri, dan
   mencocokkan tiap klaim. Klaim yang tidak bisa direproduksi tidak lolos;
   panitia bisa menghubungi tim dan wajib dijawab dalam 2×24 jam.
2. **Kewajiban Top 20** (dalam 3×24 jam setelah pengumuman): daftar tools +
   versi (termasuk model AI), write-up 500–1500 kata, dan feedback. Draft
   write-up ada di [`WRITEUP.md`](WRITEUP.md), daftar tools + versi di
   [`TOOLS.md`](TOOLS.md).

Repo ini sekarang berfungsi sebagai arsip bukti + bahan jawaban audit. Jangan
hapus `submissions/<seed>/` (screenshot, HAR, `raw/`, `evidence.json`).

### Catatan kejujuran atas versi yang sudah terunggah

Dossier yang sudah masuk (`SUB-9DEBD158`) dirender oleh versi kode **sebelum**
perbaikan terakhir, jadi ada dua ketidakcocokan yang harus disebut terbuka bila
auditor bertanya:

- `tools_used` versi itu mencantumkan `crt.sh` dan `urlscan.io` yang **tidak
  pernah dipanggil**. Kemampuan itu sekarang benar-benar ada di
  `app/discovery/infra.py` (handshake TLS sendiri + scan record sendiri) dan
  `tools_used` digenerate dari collector yang benar-benar jalan.
- `evidence_page` versi itu hasil perkiraan, jadi bisa meleset satu halaman.
  `python -m app repair --seed <domain>` mengukur ulang dari text layer PDF dan
  menulis `claims.json.bak` sebelum mengubah apa pun.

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

**Satu upload = satu domain utama.** Klaster yang punya beberapa situs utama
dikirim sebagai submission terpisah (tiap submission seed-nya sendiri, satu
`claims.json` + satu PDF). Hubungkan klaster dengan `cluster_claim` (maks 200
domain lain yang diyakini satu operator). Batas lain: submission baru per 5
menit, update bukti maks 5 kali per submission, dan submission ke-61 dst
dinilai ×0,5 — jadi kirim yang terbaik lebih dulu, bukan yang terbanyak.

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
python -m app takedown --seed <domain> --finalize --recapture   # capture ulang dulu (opsional)
python -m app repair --seed <domain>              # betulkan evidence_page dositer yang sudah ada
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

### `repair` — membetulkan dositer yang **sudah** ter-render

Kalau `claims.json` dan `dossier.pdf` sudah ada (mis. hasil CI sebelumnya, atau
sudah terlanjur diunggah), tidak perlu capture ulang:

```bash
python -m app repair --seed <domain>            # atau --claims a.json --pdf a.pdf
```

Perintah ini membaca text layer PDF, mencari baris `KODE — ringkasan` milik tiap
item, lalu menulis ulang `evidence_page` (backup: `claims.json.bak`, salinan
`upload/claims.json` ikut diperbarui) dan langsung mem-validasi ulang. Tidak ada
bukti yang ditambah/diubah — hanya nomor halaman yang dibetulkan.

### `tools_used` dan `ai_used`: hanya yang benar-benar dipakai

`tools_used` **dihasilkan dari jejak nyata** (`CollectorContext.sources`), bukan
ditulis tangan: Playwright/Chrome + HAR, `httpx`, `socket`/DNS, handshake TLS
(`Python ssl`), RDAP (`rdap.org`) kalau ada item `ACT_*`, dan ReportLab + pypdf
untuk dossier. Daftar lama `crt.sh` / `urlscan.io` dihapus karena **tidak pernah
dipanggil**; fungsinya diganti kode sendiri di `app/discovery/infra.py`:

- **crt.sh** → handshake TLS sendiri: penerbit, masa berlaku, SHA-256, dan daftar
  SAN sertifikat (dipakai `cluster.py` sebagai sinyal klaster; hanya domain
  se-brand yang masuk `cluster_claim`),
- **urlscan.io** → "scan record" sendiri di `EVID_ACTIVE`: URL final, rantai
  redirect, IP, Server, TLS, ukuran HAR/screenshot — semuanya bisa direproduksi
  dari `submissions/<domain>/raw/`.

`ai_used`: Netra dinonaktifkan panitia dan pipeline tidak memanggilnya (semua
kolektor deterministik), tetapi playbook (hal. 14) menilai **seluruh submission 0
bila `ai_used` tidak menyebut "deepseek"**. Karena itu deklarasi tetap ditulis dan
bagian "Metode" menyatakannya terbuka (termasuk bila `ai_usage.jsonl` kosong).
Kalau panitia sudah memastikan aturan itu gugur: `run --no-ai-claim`.

## Otomasi (GitHub Actions)

> **Aturan keras (keamanan): jangan pernah menjalankan crawler/pipeline di mesin
> lokal.** Situs judol membawa JS berbahaya, malware, dan fingerprinting; satu
> kunjungan dari perangkat pribadi/VPS pribadi bukan risiko yang layak diambil.
> Semua yang **menyentuh domain target** — `run`, `browse`, `actions` (packet /
> `--verify`), dan `takedown` (kit / `--finalize`, karena ia melakukan satu HTTP
> pasif + lookup RDAP) — dijalankan **hanya** lewat workflow_dispatch, lalu
> hasilnya diambil dari artifact. Yang boleh lokal cuma perintah yang **tidak
> menyentuh jaringan/target**: `init`, `validate`, `score`, `repair`, `harvest`
> (parsing HTML/HAR lokal), `selfcheck`, `takedown --record`, `actions --add`,
> `actions --status`. Tidak ada crawl dari laptop. Titik.
>
> Aturan ini **ditegakkan di kode**: `python -m app run|browse|actions|takedown`
> menolak jalan (exit 3) kecuali `GITHUB_ACTIONS`/`CI` ter-set, dengan override
> darurat `JUDOL_ALLOW_LOCAL_NET=1` (memunculkan WARNING).

Workflow: `.github/workflows/collect.yml`.

- **push / pull_request** → hanya *lint + selfcheck* (tanpa secret).
- **workflow_dispatch** (manual, dari tab Actions):
  - isi `url` → buka di **Chrome asli** (Playwright), ikuti redirect cloaking,
    simpan HAR + screenshot (`browse`).
  - atau isi `seed` → pipeline otomatis: capture homepage + deposit, jalankan
    semua collector, susun dossier + claims. Opsional isi `team` + `contact`.
    File siap upload ada di artifact: `upload/claims.json` + `upload/dossier.pdf`.
  - `task: takedown` → runner mengunduh artifact lama (`artifact_run_id`, kosong =
    run terakhir yang sukses), menaruhnya di `submissions/<seed>/`, lalu membangun
    ulang kit abuse dari `upload/dossier.pdf` + `raw/` — tanpa crawl dan tanpa
    menyentuh laptop.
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

### Dari tiket asli sampai `upload/` yang baru

```bash
python -m app takedown --seed <domain> --contact you@example.com      # 1. siapkan kit
# 2. submit form/email, simpan nomor + screenshot konfirmasi
python -m app takedown --seed <domain> --record ACT_ADUAN --ref 12345 --note "aduankonten.id"
python -m app takedown --seed <domain> --record ACT_TICKET --ref HS-998 --note "hosting"
python -m app takedown --seed <domain> --finalize                     # 3. render ulang
python -m app validate --seed <domain>                                # 4. cek sebelum update
```

`--finalize` **tidak** crawl ulang: ia me-render ulang dossier dari
`evidence.json` + `browser.json` + `raw/` yang sudah ada, menambahkan baris
`ACT_*` dari `actions.json`, mengukur ulang setiap `evidence_page`, dan
mempertahankan `team`, `submission_id`, `cluster_claim`, serta `tools_used` dari
`claims.json` yang sudah diunggah (jadi update-nya konsisten). `upload/` lama
disalin ke `upload-prev/<stamp>/` sebelum ditimpa. Pakai `--recapture` hanya bila
memang ingin capture baru (situs bisa saja sudah 403/berubah).

### Kalau workspace-nya hilang (artifact diunduh ulang)

`submissions/` di-*gitignore*, jadi satu-satunya salinan tahan lama adalah artifact
GitHub Actions. Kit tetap bisa dibangun dari folder artifact apa adanya:

```bash
# taruh folder artifact di submissions/<seed>/ (atau set SUBMISSIONS_DIR)
python -m app takedown --seed <domain> --contact you@example.com
# -> "takedown: lampiran siap -> dossier.pdf, screenshot.png"
```

Lampiran dicari otomatis (`dossier.pdf` di root workspace **atau** `upload/`,
screenshot `.png` terbesar, `capture.har` bila ada), lalu dicetak di terminal dan
di bagian "Lampiran yang ikut terkirim" pada `takedown/INDEX.md`. Kalau ada yang
tidak ketemu, kit tetap dibuat tetapi memberi tahu file mana yang kurang — jadi
tidak ada laporan yang terkirim tanpa bukti secara diam-diam.

### `REPORT_LOG.md` — ledger ref ID (di-track git)

`submissions/` bisa terhapus; nomor tiket asli tidak boleh ikut hilang. Setiap
`--record` menambah satu baris ke `REPORT_LOG.md` di root repo (append-only, tidak
dobel untuk ref yang sama), sehingga bukti `ACT_*` tetap ada walau workspace
lenyap:

```bash
python -m app takedown --seed <domain> --record ACT_ADUAN --ref 12345 --note aduankonten.id
# actions.json (workspace) + REPORT_LOG.md (repo, bisa di-commit)
```

## Catatan

Jangan commit kredensial / API key. Lihat `.gitignore`.
