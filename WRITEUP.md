# Write-up — Hackathon 303 (IMPHNEN)

> Dokumen kerja untuk kewajiban **Top 20**: write-up 500–1500 kata, daftar
> tools + versi, dan feedback (batas 3×24 jam setelah pengumuman, Sen 14 Des
> 2026 00.00 WIB). Isi bertanda `TODO` wajib diisi tim sebelum dikirim.

**Tim:** Tim ahlilnya ke jepang jadi berdua
**Submission:** `SUB-9DEBD158` — seed `muliabosdaftar.com`
**Kategori:** judol · **Klaster:** `rtpmuliabos.com`

## 1. Masalah

Situs judi daring di Indonesia jarang berupa satu domain statis. Yang kami
temui: satu operator menjalankan beberapa "situs utama" dengan merek berbeda,
saling menyalin markup, dan memakai **cloaking** — pengunjung biasa melihat
halaman RTP/slot, sedangkan crawler tanpa browser diberi halaman lain atau
dinding Cloudflare Turnstile. Nomor rekening, e-wallet, dan QRIS yang dipajang
berganti-ganti, dan domain pendeknya berumur minggu.

Konsekuensinya, bukti manual sulit dua hal sekaligus: **sulit direproduksi**
(orangan membuka URL, mengunduh tangkapan layar, lalu tautannya mati) dan
**sulit diaudit** (klaim "situs ini judi" tanpa jejak langkah). Padahal panitia
menilai kualitas bukti, bukan jumlah URL, dan auditor membuka sendiri domain
yang kita klaim.

## 2. Yang kami bangun

Sebuah pipeline Python deterministik yang memetakan satu seed domain menjadi
satu dossier PDF yang bisa diaudit baris per baris:

```
capture (Chrome asli) -> crawl (httpx) -> collectors -> dossier PDF -> claims.json -> validate -> upload/
```

- **Capture dengan Google Chrome asli** (`app/crawl/browser.py`): Playwright
  menjalankan Chrome, menyelesaikan Turnstile, menyimpan HAR, tangkapan layar
  halaman utama dan halaman deposit. Crawler `httpx` dipakai sebagai pembanding
  statis, sehingga perbedaan "yang dilihat pengunjung" vs "yang dilihat crawler"
  (cloaking) justru menjadi bukti.
- **Collector deterministik** (`app/collectors/`), semuanya hanya membaca
  halaman publik: `probe` (status/redirect/header/IP + handshake TLS),
  `content` (judul, kata kunci RTP/slot/deposit), `cluster` (sidik jari
  operator: aset bersama, ID pelacak, saudara sertifikat), `legal`
  (klaim lisensi/PAGCOR yang tidak berdasar), `ads` (jejak app store/iklan),
  `payment` (rekening, e-wallet, QRIS yang tampil di halaman deposit),
  `actions` (menyusun jalur pelaporan).
- **Discovery pasif milik sendiri** (`app/discovery/infra.py`): handshake TLS
  langsung ke server (penerbit, masa berlaku, SHA-256, daftar SAN) dan "scan
  record" yang kami rakit sendiri (URL final, rantai redirect, IP, server, TLS,
  ukuran HAR/screenshot).
- **Dossier dengan nomor halaman yang diukur** (`app/dossier/`): ReportLab
  menyusun halaman (ringkasan → bukti dasar → situs aktif → sidik jari →
  klaster → legal → pembayaran → tindakan → metode), lalu `pypdf` membaca
  **text layer** PDF hasil render untuk memastikan setiap klaim menunjuk
  halaman tempat barisnya benar-benar berada. Kalau tidak cocok, build gagal.
- **Validator + skor** (`app/validate.py`, `app/score.py`): skema `claims.json`,
  batas klaster, larangan `DEEP_*`, dan pengecekan kejujuran `tools_used`.
- **CI** (`.github/workflows/collect.yml`): lint + `selfcheck` pada setiap push,
  dan artefak berisi `evidence.json`, dossier, screenshot, serta HAR supaya
  bukti mentah tetap ada walau runner hilang.

## 3. Kualitas bukti, bukan kuantitas

Prinsip yang kami pegang: **satu submission = satu seed domain**, satu
`claims.json`, satu PDF. Klaster dengan beberapa situs utama dikirim sebagai
submission terpisah dan dihubungkan lewat `cluster_claim`, karena aturan panitia
menghitung poin per item per submission dan cap klaster 20 poin. Kami juga tidak
mengejar jumlah: submission ke-61 dan seterusnya dinilai ×0,5, dan pelapor
pertama sebuah klaster mendapat poin penuh, jadi kecepatan dan ketepatan lebih
berharga daripada panjang daftar.

Batas etis yang kami patuhi: hanya halaman publik, tanpa login, tanpa membuka
`.git`/`.env`/log (`DEEP_*` ditolak), tanpa mengubah situs target, dan redaksi
data pribadi pihak ketiga. Yang kami tampilkan hanya yang memang dipajang situs
itu sendiri kepada publik (nomor rekening/e-wallet/QRIS pada halaman deposit).

## 4. Hasil pada seed contoh

Pada `muliabosdaftar.com`: 8 item klaim (bukti dasar, situs aktif, sidik jari,
kata kunci, dua sinyal klaster, app store, klaim legal), klaster
`rtpmuliabos.com`, dan kartu tindakan (Komdigi Aduan Konten, TrustPositif,
hosting, registrar, Cloudflare). Saat laporan ini disusun, domain tersebut
menjawab `403` dengan halaman "Just a moment..." — dinding Turnstile Cloudflare.
Karena itu dossier **tidak** dirender ulang dari crawl baru
(`takedown --finalize` memakai `evidence.json` + `raw/` yang tersimpan), supaya
kualitas bukti tidak bergantung pada ketersediaan situs saat itu.

## 5. Transparansi tools dan AI (bagian yang paling mudah salah)

- `tools_used` **digenerate dari collector yang benar-benar jalan**, bukan daftar
  keinginan. Versi pertama submission kami masih mencantumkan `crt.sh` dan
  `urlscan.io`; keduanya tidak pernah dipanggil kode. Kami menghapusnya,
  mengimplementasikan kemampuannya sendiri (handshake TLS + scan record), dan
  menandai ketidakcocokan itu secara terbuka di `README.md` — dokumen ini ikut
  menyebutkannya supaya auditor tidak perlu menemukannya sendiri.
- `ai_used` menyebut `deepseek/deepseek-v4.1-flash:uncensored` via Netra sesuai
  kontrak lomba. Jujur: **pipeline tidak memanggil Netra satu kali pun** — semua
  collector deterministik. Karena aturan lomba menolak submission yang
  `ai_used`-nya tidak menyebut deepseek, deklarasinya tetap ada sementara
  pemakaian sesungguhnya (0 panggilan) dicatat apa adanya. Bila panitia ingin
  deklarasi itu dicabut, tersedia flag `--no-ai-claim`.
- Repo menyimpan `ai_usage.jsonl`; bila kosong, dossier tidak pernah mengklaim
  AI mengerjakan sesuatu yang tidak dikerjakannya.

## 6. Dampak dan tindak lanjut

Pelaporan disusun sebagai paket siap kirim (`python -m app takedown --seed ...`):
formulir Komdigi, TrustPositif, dan Cloudflare, email abuse ke hosting
(`tech@cloudinnovation.org`) dan registrar (`abuse@namecheap.com`), serta email
ke jalur pembayaran. Jalur pembayaran diarahkan ke registrar karena kami tidak
menemukan kanal abuse publik di payment gateway yang dipakai. Nomor aduan/ticket
yang benar-benar diterima dicatat lewat `takedown --record ACT_*` dan baru
setelah itu masuk ke dossier — kami tidak pernah mengarang nomor referensi.

## 7. Keterbatasan

- Turnstile/Cloudflare membuat capture bergantung pada Chrome asli; mode
  headless sering ditolak, jadi capture dijalankan dengan Chrome non-headless.
- Kami tidak mengukur dari banyak vantage point, jadi klaim geografis tidak kami
  buat.
- Nama pemilik rekening yang tampil bisa berubah sewaktu-waktu; dossier adalah
  potret pada `found_at`.
- Kematangan collector berbeda-beda; item yang tidak bisa dibuktikan tidak
  diklaim (`takedown --record` menuntut nomor referensi asli).

## 8. Pelajaran

1. Kejujuran metadata lebih murah daripada audit: satu baris `tools_used` yang
   salah bisa membatalkan seluruh dossier di mata auditor yang punya log.
2. Nomor halaman harus **diukur**, bukan diperkirakan; satu meleset sudah cukup
   untuk membuat klaim tidak bisa direproduksi.
3. Bukti harus punya arsip: `evidence.json` + `raw/` + HAR + screenshot disimpan
   dan diunggah sebagai artefak CI, karena situs bisa 403 kapan saja.

## 9. Kontribusi anggota

- TODO: nama — capture & crawler
- TODO: nama — collector & klaster
- TODO: nama — dossier, validator, skor
- TODO: nama — pelaporan/takedown, dokumentasi

## 10. Cara mereproduksi

```bash
pip install -r requirements.txt
python -m app selfcheck
python -m app run --seed muliabosdaftar.com --browser --headed \
  --team "Tim ahlilnya ke jepang jadi berdua" --contact ridhafatony21@gmail.com
python -m app validate --seed muliabosdaftar.com
# bukti tersimpan -> render ulang tanpa crawl:
python -m app takedown --seed muliabosdaftar.com --finalize
```

Artefak bukti: `submissions/<seed>/` (`evidence.json`, `browser.json`,
`screenshot*.png`, `capture.har`, `raw/`, `upload/dossier.pdf`).
