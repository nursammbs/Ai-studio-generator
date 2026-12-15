# Local Clipper

Alat lokal untuk mengubah video panjang yang kamu miliki haknya menjadi
klip vertikal pendek siap review: transkripsi lokal (faster-whisper),
usulan jendela klip yang mulai dan berakhir di kalimat utuh, caption
terbakar (burned-in) plus sidecar SRT, dan validasi hasil render dengan
ffprobe. Semua berjalan di mesinmu sendiri — tidak ada upload otomatis,
tidak ada janji views atau penghasilan.

Dikembangkan bersama **Muse**, asisten AI dari TINA
([@nursammbs](https://github.com/nursammbs)).

## Fitur

- Transkripsi lokal CPU/int8 dengan faster-whisper (model `base` default),
  koreksi glosarium tanpa mengubah timestamp kata.
- Usulan klip 30–60 detik berbasis kepadatan kata, selalu berakhir di
  kalimat selesai; manusia tetap yang memilih.
- Caption ASS terbakar + SRT sidecar, frasa maks. 8 kata / 1,8 detik.
- **Caption karaoke per kata** (`--karaoke`): kata yang sedang diucapkan
  tersorot kuning mengikuti timing per kata dari transkrip.
- **Preset ekspor** (`--preset`):
  - `full-hd` — 1080×1920 (default).
  - `reels` / `shorts` — 720×1280 dengan **safe-zone caption**: margin
    kanan lebih lebar menghindari rel tombol aksi, margin bawah lebih
    besar menghindari UI caption/username/musik, jadi teks tidak tertutup
    antarmuka platform.
- Mode framing `stretch` / `crop` / `pad`, fade in/out, pengukuran
  loudness, dan penggunaan ulang klip tervalidasi bila pengaturan render
  tidak berubah.
- Pengukuran WER terhadap transkrip TXT yang sudah dicek manusia.

## Cara pakai (CLI)

Syarat: Python 3.10+, FFmpeg + ffprobe di `PATH` (dengan filter
`subtitles`/libass dan libx264).

```bash
cd revenue-engine
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-clipper.txt

# Klip Full HD biasa
python -m local_clipper video.mp4 --language id

# Klip Reels 720x1280 safe-zone dengan caption karaoke per kata
python -m local_clipper video.mp4 --language id --preset reels --karaoke

# Pilih jendela tertentu, ekspor ZIP
python -m local_clipper video.mp4 --picks 2,8 --export-zip
```

Hasil tersimpan di `outputs/<job-id>/` (klip MP4, ASS, SRT, transkrip,
laporan). Hapus folder job untuk menghapus sumber dan ekspornya.

Antarmuka Streamlit juga tersedia: `streamlit run app.py`.

## Tes

```bash
cd revenue-engine
python -m unittest discover -s tests -v
```

Tes render memakai video fixture sintetis kecil (ffmpeg lavfi) dan
dilewati otomatis bila ffmpeg tidak tersedia.

## Lisensi

Kode Local Clipper (`local_clipper/` dan `tests/`) berlisensi
[MIT](LICENSE). Model, font, footage, dan musik yang kamu pakai bisa
memiliki lisensi berbeda — periksa sendiri sebelum publikasi. Hanya
proses rekaman yang kamu miliki atau berhak kamu gunakan.
