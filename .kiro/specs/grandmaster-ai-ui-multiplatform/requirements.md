# Requirements Document

## Introduction

Fitur ini memperbarui tampilan antarmuka aplikasi Chess Bot yang sudah ada (`app.py` + `bot.py`) menjadi tampilan "Grandmaster AI" dengan dark theme, cyan accent, dan branding premium. Selain memperbarui tampilan, fitur ini juga membuat aplikasi dapat dijalankan secara native di berbagai platform (Windows, macOS, Linux) dan secara opsional di mobile (Android/iOS) melalui pendekatan web-app responsif.

Aplikasi yang ada menggunakan Flask + Socket.IO sebagai backend dan HTML/CSS/JavaScript sebagai frontend. Strategi multiplatform yang dipilih adalah:
1. **Desktop native**: Menggunakan PyWebView atau Electron untuk membungkus aplikasi Flask menjadi desktop app dengan window native.
2. **Web (existing)**: Tetap mendukung akses via browser seperti sebelumnya.
3. **Mobile**: Antarmuka responsif yang dapat diakses via browser mobile.

---

## Glossary

- **Dashboard**: Halaman utama yang menampilkan status bot, papan catur, analisis, dan kontrol.
- **Bot**: Instansi `ChessBot` yang berjalan di background dan mengontrol browser Selenium.
- **ELO**: Sistem rating pemain catur.
- **EVAL**: Nilai evaluasi posisi catur dari engine (dalam satuan pion, contoh: +1.45).
- **DEPTH**: Kedalaman pencarian engine saat menganalisis posisi.
- **FEN**: Format notasi untuk merepresentasikan posisi papan catur.
- **Tactical_Opportunity**: Peluang taktis yang terdeteksi engine pada posisi saat ini (fork, pin, mate in N, dll).
- **Live_Match_Analysis**: Bagian UI yang menampilkan informasi pertandingan aktif secara real-time.
- **Stats_Bar**: Baris informasi yang menampilkan EVAL, DEPTH, dan TIME.
- **Move_Indicator**: Panah visual di atas papan catur yang menunjukkan langkah yang disarankan.
- **Bottom_Nav**: Navigasi bawah dengan ikon Home, Analysis, Games, Profile.
- **PyWebView**: Library Python untuk membungkus web app menjadi window native desktop.
- **Responsive_Layout**: Tata letak yang menyesuaikan diri dengan ukuran layar.
- **Dark_Theme**: Skema warna gelap dengan background `#0d1117` dan aksen cyan `#00d4ff`.
- **Grandmaster_AI**: Nama branding untuk antarmuka baru chess bot ini.

---

## Requirements

### Requirement 1: Dark Theme dan Branding Grandmaster AI

**User Story:** Sebagai pengguna, saya ingin tampilan aplikasi menggunakan dark theme dengan branding "Grandmaster AI" agar terlihat profesional dan nyaman digunakan.

#### Acceptance Criteria

1. THE Dashboard SHALL menggunakan background color `#0d1117` (relative luminance ≤ 0.05) sebagai warna dasar seluruh halaman, terukur pada elemen `<body>`.
2. THE Dashboard SHALL menampilkan header dengan teks "Grandmaster AI" yang visible pada setiap halaman tanpa scroll.
3. THE Dashboard SHALL menampilkan ELO rating bot di header dalam format "[N] ELO" (contoh: "2850 ELO") dan memperbarui nilai tersebut dalam ≤ 2 detik setelah event `board_update` membawa `current_elo` diterima; WHEN `current_elo` bernilai 0 atau tidak hadir, THE Dashboard SHALL menampilkan "— ELO" sebagai fallback.
4. THE Dashboard SHALL menggunakan warna aksen `#00d4ff` pada elemen-elemen berikut: tombol aktif/CTA (background atau border), link yang sedang di-hover, ikon nav-item aktif, highlight kotak papan yang dipilih, dan indikator giliran bermain.
5. THE Dashboard SHALL memuat font "Inter" sebagai prioritas pertama; WHEN "Inter" tidak tersedia, fallback berurutan adalah "Segoe UI", "Helvetica Neue", "Arial", lalu `sans-serif`.
6. WHEN halaman pertama kali dimuat, THE Dashboard SHALL menampilkan simbol Unicode ♟ (U+265F) atau gambar SVG king/pawn di sebelah kiri teks "Grandmaster AI" pada header.

---

### Requirement 2: Live Match Analysis Section

**User Story:** Sebagai pengguna, saya ingin melihat informasi pertandingan aktif secara real-time agar dapat memantau jalannya permainan.

#### Acceptance Criteria

1. THE Live_Match_Analysis SHALL menampilkan label "LIVE MATCH ANALYSIS" sebagai teks uppercase di bagian atas section, visible tanpa scroll pada viewport ≥ 320px.
2. WHEN event `board_update` membawa field `white_player` dan `black_player`, THE Live_Match_Analysis SHALL memperbarui judul pertandingan menjadi "[white_player] vs. [black_player]" dalam ≤ 1 detik; WHEN salah satu field kosong atau tidak hadir, THE Dashboard SHALL menampilkan "Unknown" untuk field yang kosong tersebut.
3. THE Stats_Bar SHALL menampilkan tepat tiga metrik secara berdampingan dalam urutan: EVAL (nilai float dengan prefiks "+" jika positif, contoh: "+1.45"), DEPTH (integer tanpa desimal, contoh: "42"), TIME (format MM:SS, contoh: "04:12").
4. WHEN nilai EVAL ≥ 0, THE Stats_Bar SHALL menampilkan teks EVAL dengan warna `#00d4ff` (cyan).
5. WHEN nilai EVAL < 0, THE Stats_Bar SHALL menampilkan teks EVAL dengan warna `#ff4d4d` (merah).
6. WHEN tidak ada game aktif (field `game_active` bernilai `false` atau tidak hadir dalam `board_update`), THE Live_Match_Analysis SHALL menampilkan teks "Waiting for game..." pada area judul pertandingan.
7. THE Stats_Bar SHALL memperbarui semua tiga metrik setiap kali event `board_update` diterima dari server.

---

### Requirement 3: Tampilan Papan Catur Dark Theme

**User Story:** Sebagai pengguna, saya ingin papan catur ditampilkan dengan dark theme yang konsisten agar mudah membaca posisi buah catur.

#### Acceptance Criteria

1. THE Dashboard SHALL merender papan catur 8x8 dengan kotak gelap berwarna `#1e2832` dan kotak terang berwarna `#2d3f50`, alternating per standar pola papan catur.
2. THE Dashboard SHALL menampilkan label koordinat file (a–h) di sisi bawah papan dan label rank (1–8) di sisi kiri papan, keduanya selalu visible.
3. WHEN pengguna mengklik sebuah kotak yang berisi buah catur, THE Dashboard SHALL menambahkan highlight visual dengan warna cyan semi-transparan pada kotak tersebut; WHEN pengguna mengklik kotak lain atau area di luar papan, THE Dashboard SHALL menghapus highlight tersebut.
4. THE Dashboard SHALL menampilkan buah catur menggunakan simbol Unicode standar (♙♘♗♖♕♔ / ♟♞♝♜♛♚) atau SVG, dengan ukuran tidak kurang dari 70% lebar kotak papan.
5. WHEN bot menghitung langkah terbaik dan field `best_move` hadir dalam `board_update`, THE Dashboard SHALL menampilkan Move_Indicator berupa panah dari kotak asal ke kotak tujuan dengan warna `#00d4ff`.
6. WHEN `best_move` tidak hadir atau bernilai null dalam `board_update`, THE Dashboard SHALL tidak menampilkan Move_Indicator apapun.
7. THE Dashboard SHALL menampilkan label statis "Current Position" di atas atau di bawah papan catur.
8. WHEN field `turn` dalam `board_update` bernilai `"white"`, THE Dashboard SHALL menampilkan "White to move"; WHEN bernilai `"black"`, SHALL menampilkan "Black to move", keduanya dengan warna `#00d4ff`.

---

### Requirement 4: Panel Kontrol Play

**User Story:** Sebagai pengguna, saya ingin tombol play yang jelas dan mudah diakses agar dapat meminta bot membuat langkah dengan cepat.

#### Acceptance Criteria

1. WHEN field `best_move` hadir dan bukan null dalam data `board_update` terbaru, THE Dashboard SHALL menampilkan tombol utama berlabel "▶ Play [move]" (contoh: "▶ Play e4") dengan background `#00d4ff` dan teks berwarna gelap.
2. WHEN field `best_move` tidak hadir, null, atau bot belum selesai menghitung, THE Dashboard SHALL menampilkan tombol utama berlabel "▶ Calculate" sebagai gantinya.
3. WHEN pengguna menekan tombol "▶ Play [move]", THE Dashboard SHALL mengirim event Socket.IO `force_move` dengan payload `{move: "[move]"}` ke server dalam ≤ 500ms.
4. THE Dashboard SHALL menampilkan tombol "..." di sebelah kanan tombol utama; WHEN tombol "..." ditekan, THE Dashboard SHALL menampilkan menu dengan item: "Pause", "Resume", dan "Re-sync".
5. WHEN field `bot_status` dalam `board_update` bernilai `"paused"`, THE Dashboard SHALL menampilkan tombol utama berlabel "▶ Resume" sebagai pengganti "▶ Play [move]" atau "▶ Calculate".
6. WHEN field `bot_status` dalam `board_update` bernilai `"stopped"`, THE Dashboard SHALL menampilkan tombol utama berlabel "Start Bot" dengan background `#00d4ff`.

---

### Requirement 5: Section Tactical Opportunities

**User Story:** Sebagai pengguna, saya ingin melihat peluang taktis yang terdeteksi engine agar dapat memahami strategi yang sedang dimainkan.

#### Acceptance Criteria

1. THE Dashboard SHALL menampilkan section dengan heading "Tactical Opportunities" dan badge berteks "[N] FOUND" (N = integer 0–99) yang mencerminkan jumlah item dalam array `tactical_opportunities` dari event `board_update` terbaru.
2. THE Dashboard SHALL menampilkan satu kartu per Tactical_Opportunity, di mana setiap kartu berisi: (a) tag taktik sebagai string uppercase (contoh: "MATE IN 4", "FORK"), (b) field `description` maksimal 80 karakter, dan (c) probability bar yang lebar-isinnya proporsional terhadap field `success_rate` (0–100).
3. THE Dashboard SHALL merender probability bar sebagai elemen `<div>` atau `<progress>` horizontal dengan fill-width = `success_rate`% dan warna fill `#00d4ff`.
4. WHEN tidak ada item dalam array `tactical_opportunities` (array kosong atau field tidak hadir), THE Dashboard SHALL menampilkan teks "No tactical opportunities detected" dan TIDAK merender kartu apapun.
5. IF jumlah Tactical_Opportunity > 5, THEN THE Dashboard SHALL menampilkan hanya 5 kartu pertama dan tombol "Show More"; WHEN tombol "Show More" ditekan, THE Dashboard SHALL menampilkan semua kartu yang tersisa.
6. WHEN event `board_update` diterima, THE Dashboard SHALL mengganti seluruh daftar kartu dengan data baru dari event tersebut dan mereset state "Show More" ke kondisi collapsed (5 kartu teratas).

---

### Requirement 6: Bottom Navigation Bar

**User Story:** Sebagai pengguna, saya ingin navigasi bawah yang jelas agar dapat berpindah antar section aplikasi dengan mudah, terutama di layar kecil (mobile).

#### Acceptance Criteria

1. THE Bottom_Nav SHALL menampilkan tepat empat item navigasi dalam urutan: Home, Analysis, Games, Profile — masing-masing dengan ikon SVG atau Unicode dan label teks visible di bawah ikon.
2. THE Bottom_Nav SHALL ditampilkan dengan `position: fixed` di bagian bawah viewport sehingga selalu terlihat saat konten di-scroll.
3. WHEN halaman pertama kali dimuat, THE Bottom_Nav SHALL menyorot item "Home" sebagai active state; WHEN pengguna mengklik item lain, THE Bottom_Nav SHALL memindahkan active state ke item tersebut dan menampilkan konten section yang bersesuaian (Home → dashboard utama, Analysis → panel analisis, Games → riwayat games, Profile → konfigurasi).
4. THE Bottom_Nav SHALL menggunakan background `#161b22` yang berbeda secara visual dari background konten utama `#0d1117`.
5. WHERE lebar viewport ≥ 768px, THE Bottom_Nav SHALL berubah menjadi sidebar navigasi kiri dengan lebar tetap dan menampilkan konten yang identik (ikon + label) dengan posisi yang sama persis seperti versi bottom nav.
6. WHEN item navigasi dalam keadaan active, THE Bottom_Nav SHALL menampilkan ikon dengan warna `#00d4ff` DAN label dengan font-weight bold untuk membedakan secara visual dari item non-active.

---

### Requirement 7: Responsivitas Multi-Platform

**User Story:** Sebagai pengguna, saya ingin aplikasi dapat berjalan dengan baik di Windows, macOS, Linux, dan browser mobile agar tidak terbatas pada satu platform.

#### Acceptance Criteria

1. THE Dashboard SHALL menggunakan CSS flexbox atau grid sehingga semua konten menyesuaikan lebar viewport tanpa horizontal scroll pada viewport ≥ 320px.
2. WHEN lebar viewport < 768px, THE Dashboard SHALL menampilkan layout satu kolom dengan urutan: header → live match → papan catur → panel kontrol → tactical opportunities → bottom nav.
3. WHEN lebar viewport ≥ 768px, THE Dashboard SHALL menampilkan layout dua kolom: papan catur di kolom kiri dan panel analisis + tactical opportunities di kolom kanan.
4. THE Dashboard SHALL dapat diakses tanpa error fatal pada Chrome ≥ 90, Firefox ≥ 88, Safari ≥ 14, dan Edge ≥ 90 tanpa instalasi plugin tambahan.
5. WHEN `run_desktop.py` dijalankan dan PyWebView gagal diinisialisasi, THE Dashboard SHALL mencetak ke stderr: "PyWebView initialization failed: [pesan error asli]. Desktop mode unavailable." dan mengakhiri proses dengan exit code 1.
6. WHEN `run_desktop.py` dijalankan dan PyWebView berhasil diinisialisasi, THE Dashboard SHALL membuka window native dengan judul "Grandmaster AI" dan memuat URL Flask secara otomatis.
7. THE Dashboard SHALL memiliki file `requirements-desktop.txt` yang berisi minimal entri `pywebview` dengan versi yang di-pin (contoh: `pywebview==4.4.1`).
8. THE Dashboard SHALL memiliki script `run_desktop.py` di root project yang meluncurkan server Flask di thread terpisah lalu membuka window PyWebView.

---

### Requirement 8: Real-Time WebSocket Integration

**User Story:** Sebagai pengguna, saya ingin tampilan UI diperbarui secara real-time tanpa harus me-refresh halaman agar selalu melihat status terkini.

#### Acceptance Criteria

1. THE Dashboard SHALL menginisialisasi koneksi Socket.IO ke server dalam ≤ 2 detik setelah event `DOMContentLoaded` halaman; WHEN koneksi berhasil, THE Dashboard SHALL menampilkan indikator status "Connected" berwarna hijau.
2. WHEN event `board_update` diterima, THE Dashboard SHALL memperbarui papan catur, Stats_Bar (EVAL/DEPTH/TIME), indikator giliran bermain, dan daftar Tactical_Opportunities dalam ≤ 500ms tanpa reload halaman.
3. WHEN event `log` diterima, THE Dashboard SHALL menambahkan baris baru ke panel log dengan format "[HH:MM:SS] [emoji_level] [message]"; jumlah maksimum baris yang disimpan di DOM adalah 200 (baris tertua dihapus jika melebihi batas).
4. WHEN event `status_change` diterima dengan field `status`, THE Dashboard SHALL memperbarui label status bot di header menjadi nilai `status` tersebut ("Running", "Stopped", atau "Paused") dalam ≤ 300ms.
5. WHEN koneksi WebSocket terputus, THE Dashboard SHALL menampilkan banner "Disconnected" dengan background merah di bagian atas halaman dan mencoba reconnect otomatis setiap 3 detik menggunakan mekanisme bawaan Socket.IO.
6. WHEN koneksi WebSocket berhasil terhubung kembali setelah terputus, THE Dashboard SHALL menghapus banner "Disconnected" dan menampilkan kembali indikator "Connected".

---

### Requirement 9: Panel Konfigurasi Bot

**User Story:** Sebagai pengguna, saya ingin dapat mengonfigurasi pengaturan bot (game mode, time control, warna, delay) langsung dari UI baru agar tidak perlu mengubah kode.

#### Acceptance Criteria

1. THE Dashboard SHALL menampilkan panel konfigurasi di section "Profile" yang berisi tepat tujuh field: Game Mode (dropdown), Time Control (text input), Color (toggle dengan dua opsi: "White" / "Black"), Min Delay ms (range slider 0–5000), Max Delay ms (range slider 0–5000), Engine Depth (range slider 1–20), Speed Mode (dropdown).
2. WHEN pengguna mengubah nilai salah satu field dan menekan tombol "Save Settings", THE Dashboard SHALL mengirim event Socket.IO `update_settings` dengan payload JSON berisi semua nilai tujuh field ke server.
3. WHEN panel konfigurasi pertama kali dibuka, THE Dashboard SHALL mengisi semua field dengan nilai dari field `settings` dalam event `board_update` pertama yang telah diterima; WHEN belum ada `board_update` yang diterima, THE Dashboard SHALL menampilkan nilai default: Game Mode = "Rapid", Time Control = "10+0", Color = "White", Min Delay = 500, Max Delay = 1500, Engine Depth = 15, Speed Mode = "Normal".
4. WHEN server merespons event `update_settings` dengan field `success: true`, THE Dashboard SHALL menampilkan toast notifikasi "Settings saved" selama tepat 2 detik lalu menghilang otomatis.
5. IF nilai slider Min Delay > nilai slider Max Delay saat pengguna menekan "Save Settings", THEN THE Dashboard SHALL menampilkan pesan error inline "Min delay cannot be greater than max delay" di bawah slider dan TIDAK mengirim event `update_settings` ke server.

---

### Requirement 10: Upload Teknik Catur

**User Story:** Sebagai pengguna, saya ingin dapat mengunggah file teknik catur (markdown) dari UI agar bot dapat mempelajari strategi baru tanpa restart.

#### Acceptance Criteria

1. THE Dashboard SHALL menampilkan area upload file di section "Analysis" yang menerima file dengan ekstensi `.md` dan `.txt` melalui input file HTML dengan attribute `accept=".md,.txt"`.
2. WHEN pengguna memilih file yang valid dan menekan tombol "Upload", THE Dashboard SHALL membaca konten file menggunakan FileReader API dan mengirim event Socket.IO `upload_techniques` dengan payload `{filename: string, content: string}` ke server.
3. WHEN server merespons dengan event `techniques_learned` yang berisi field `openings` (integer), `concepts` (integer), dan `heuristics` (integer), THE Dashboard SHALL menampilkan notifikasi: "Techniques learned! [openings] openings, [concepts] concepts, [heuristics] heuristics."
4. WHEN field `techniques.concepts` hadir dalam event `board_update` sebagai array, THE Dashboard SHALL merender setiap item sebagai badge berwarna berdasarkan field `category`: "opening" → warna biru, "tactic" → warna oranye, "endgame" → warna hijau, kategori lain → warna abu-abu.
5. IF ukuran file yang dipilih > 1.048.576 bytes (1MB), THEN THE Dashboard SHALL menampilkan pesan error inline "File too large (max 1MB)" dan TIDAK mengirim event `upload_techniques` ke server.
