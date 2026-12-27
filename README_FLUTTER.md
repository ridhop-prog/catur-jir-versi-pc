# Grandmaster AI — Aplikasi Flutter (HP & Laptop)

Satu codebase untuk **HP (Android/iOS)** dan **laptop (web/desktop)**.

> **Penting — arsitektur jujur:**
> Otomasi catur (Selenium + Chrome + Stockfish) **tetap berjalan di backend
> Python pada laptop**. Aplikasi Flutter ini adalah **remote dashboard**:
> memantau papan, evaluasi, statistik, dan mengendalikan bot dari HP atau
> laptop via WiFi. Bot tidak bisa berjalan *di dalam* HP karena HP tidak
> punya Chrome desktop + Selenium.

## 1. Jalankan backend agar bisa diakses HP

Backend default hanya dengar di `127.0.0.1` (laptop saja). Agar HP satu
WiFi bisa connect:

```powershell
# Windows PowerShell, dari folder catur/
$env:HOST = "0.0.0.0"
python app.py
```

Backend akan mencetak IP LAN, contoh:

```
Laptop : http://0.0.0.0:5000
HP (satu WiFi): http://192.168.1.5:5000
```

Port bisa diubah via `$env:PORT = "5001"`.

> Keamanan: `0.0.0.0` membuka dashboard ke seluruh jaringan lokal.
> Hanya pakai di WiFi rumah tepercaya, jangan di WiFi publik.

## 2. Jalankan aplikasi Flutter

```bash
cd grandmaster_app
flutter pub get
```

| Target | Perintah | Syarat |
|---|---|---|
| HP Android (USB/WiFi) | `flutter run` | Android SDK + cmdline-tools, `flutter doctor --android-licenses` |
| HP Android (file) | `flutter build apk --release` | sama seperti di atas |
| iPhone | `flutter run` | macOS + Xcode |
| Laptop (browser) | `flutter run -d chrome` | Chrome (sudah ada) |
| Laptop (file web) | `flutter build web --release` | — (hasil di `build/web/`) |
| Laptop Windows app | `flutter run -d windows` | Visual Studio + workload C++ |

**Catatan Windows saat ini:** `flutter doctor` melaporkan Android
cmdline-tools belum ada dan Visual Studio belum terinstal — jadi APK dan
`.exe` belum bisa dibuild sebelum itu dilengkapi. Web/Chrome bisa sekarang.

## 3. Connect dari HP

1. HP dan laptop **satu WiFi**.
2. Buka aplikasi → tab **Atur** → isi Server URL,
   contoh `http://192.168.1.5:5000` → **Hubungkan**.
3. URL tersimpan otomatis; dibuka lagi langsung connect.

Izin jaringan lokal sudah disiapkan:
Android `usesCleartextTraffic=true` (+ `INTERNET`),
iOS `NSAllowsArbitraryLoads` — karena server LAN memakai `http`.

## 4. Fitur aplikasi

- **Board**: papan FEN live + highlight best-move + flip otomatis.
- **Analisis**: eval bar, grafik eval, 5 line terbaik, badge taktik.
- **Kontrol**: start/stop, pause, sync, force move, resign, draw,
  PGN (tampil + salin), reset statistik.
- **Atur**: mode game, warna, time control, speed, depth, target ELO,
  semua toggle (blitz/auto-play/resign/remis/stealth), max game/sesi.
- **Log**: 400 entri terakhir, bisa dibersihkan.

Protokol sama persis dengan dashboard web (`board_update`,
`status_change`, `log`, `color_detected`, ack `get_pgn`, dll.) sehingga
web dan aplikasi HP bisa dipakai bergantian.

## 5. Validasi

```bash
flutter analyze   # harus: No issues found
flutter test      # 9 unit test model/FEN
```
