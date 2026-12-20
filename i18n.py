"""Teks aplikasi dalam 3 bahasa: Indonesia (id), Inggris (en), Mandarin (zh)."""
LANGS = [("id", "Bahasa Indonesia"), ("en", "English"), ("zh", "中文 (Mandarin)")]
LANG = "id"


def set_lang(code):
    global LANG
    LANG = code if code in dict(LANGS) else "id"


def t(key, *args):
    s = STR.get(LANG, {}).get(key)
    if s is None:
        s = STR["id"].get(key, key)
    if args:
        try:
            return s % args
        except Exception:
            return s
    return s


def _add(key, id_, en, zh):
    STR["id"][key], STR["en"][key], STR["zh"][key] = id_, en, zh


STR = {"id": {}, "en": {}, "zh": {}}
for _k, _i, _e, _z in [
    ("ready", "Siap.", "Ready.", "就绪。"),
    ("m_file", "Berkas", "File", "文件"),
    ("m_edit", "Edit", "Edit", "编辑"),
    ("m_process", "Proses", "Process", "处理"),
    ("m_settings", "Pengaturan", "Settings", "设置"),
    ("m_help", "Bantuan", "Help", "帮助"),
    ("pick_excel", "Pilih Excel", "Select Excel", "选择 Excel"),
    ("pick_folder", "Pilih Folder Foto", "Select Photo Folder", "选择照片文件夹"),
    ("pick_folder_short", "Pilih Folder", "Select Folder", "选择文件夹"),
    ("validate", "Validasi", "Validate", "验证"),
    ("open_site", "Buka Website J&T", "Open J&T Website", "打开 J&T 网站"),
    ("check_page", "Periksa Halaman", "Check Page", "检查页面"),
    ("start", "Mulai Proses", "Start", "开始处理"),
    ("pause", "Jeda", "Pause", "暂停"),
    ("stop", "Berhenti", "Stop", "停止"),
    ("retry_btn", "Ulangi yang Gagal", "Retry Failed", "重试失败项"),
    ("retry_title", "Ulangi yang Gagal", "Retry Failed", "重试失败项"),
    ("retry_hint", "Centang jenis kegagalan yang mau diulang. Hanya resi dengan jenis itu yang diproses lagi; yang sudah berhasil tidak disentuh.",
     "Tick the failure types to retry. Only those are processed again; finished ones are untouched.",
     "勾选要重试的失败类型。只重新处理这些，已成功的不会被动。"),
    ("retry_go", "Ulangi", "Retry", "重试"),
    ("retry_none", "Tidak ada resi gagal pada daftar saat ini. (Setelah aplikasi dibuka ulang, daftar dibaca ulang dari Excel.)",
     "No failed items in the current list.", "当前列表没有失败项。"),
    ("copy_all_btn", "Salin Semua", "Copy All", "复制全部"),
    ("kill_bot", "Matikan Bot", "Kill Bot", "关闭机器人"),
    ("kill_done", "Perintah berhenti dikirim ke semua bot. Bot berhenti setelah langkah yang sedang berjalan selesai (beberapa detik).",
     "Stop sent to all bots. They stop after the current step (a few seconds).", "已向所有机器人发送停止指令，当前步骤结束后停止（数秒）。"),
    ("stop_req", "Berhenti diminta. Bot berhenti setelah AWB yang sedang dikerjakan selesai.",
     "Stop requested. The bot stops after the current AWB.", "已请求停止，当前运单完成后停止。"),
    ("stop_done", "Proses dihentikan.", "Process stopped.", "处理已停止。"),
    ("up_busy_ask", "Ada bot yang masih berjalan. Matikan bot lalu lanjutkan update?",
     "A bot is still running. Stop the bots and continue with the update?", "有机器人仍在运行。要关闭机器人并继续更新吗？"),
    ("resume", "Lanjutkan", "Resume", "继续"),
    ("open_data", "Buka Folder Data", "Open Data Folder", "打开数据文件夹"),
    ("export", "Ekspor Laporan Excel...", "Export Excel Report...", "导出 Excel 报告..."),
    ("exit", "Keluar", "Exit", "退出"),
    ("copy", "Salin", "Copy", "复制"),
    ("copy_row", "Salin Baris", "Copy Row(s)", "复制行"),
    ("copy_col", "Salin Kolom", "Copy Column(s)", "复制列"),
    ("copy_all", "Salin Semua (dengan judul)", "Copy All (with headers)", "复制全部（含标题）"),
    ("select_all", "Pilih Semua", "Select All", "全选"),
    ("clear_sel", "Hapus Pilihan", "Clear Selection", "取消选择"),
    ("language", "Bahasa", "Language", "语言"),
    ("theme", "Tema", "Theme", "主题"),
    ("theme_light", "Terang", "Light", "浅色"),
    ("theme_dark", "Gelap", "Dark", "深色"),
    ("speed_menu", "Kecepatan...", "Speed...", "速度..."),
    ("speed", "Kecepatan:", "Speed:", "速度："),
    ("speed_title", "Pengaturan Kecepatan", "Speed Settings", "速度设置"),
    ("speed_hint", "Pilih tingkat kecepatan yang dipakai sekarang. Klik bintang untuk menjadikannya default saat aplikasi dibuka.",
     "Choose the speed to use now. Click the star to make it the default when the app starts.",
     "选择当前使用的速度。点击星标可将其设为程序启动时的默认速度。"),
    ("star_note", "★ = default saat aplikasi dibuka", "★ = default at startup", "★ = 启动时的默认值"),
    ("sp_auto", "Otomatis", "Auto", "自动"),
    ("sp_slow", "Lambat", "Slow", "慢"),
    ("sp_medium", "Sedang", "Medium", "中等"),
    ("sp_fast", "Cepat", "Fast", "快"),
    ("sp_fastest", "Tercepat", "Fastest", "最快"),
    ("about", "Tentang Aplikasi", "About", "关于"),
    ("about_title", "Tentang Aplikasi", "About This App", "关于本程序"),
    ("version", "Versi", "Version", "版本"),
    ("data_folder", "Folder Data", "Data Folder", "数据文件夹"),
    ("developer", "Pengembang", "Developer", "开发者"),
    ("position", "Jabatan / Instansi", "Position / Organization", "职位 / 单位"),
    ("email", "Email", "Email", "电子邮件"),
    ("phone", "Telepon / WhatsApp", "Phone / WhatsApp", "电话 / WhatsApp"),
    ("website", "Website", "Website", "网站"),
    ("address", "Alamat", "Address", "地址"),
    ("notes", "Catatan", "Notes", "备注"),
    ("about_edit", "Edit Info Pengembang", "Edit Developer Info", "编辑开发者信息"),
    ("about_empty", "Info pengembang belum diisi. Klik tombol Edit Info Pengembang untuk mengisinya.",
     "Developer info is empty. Click Edit Developer Info to fill it in.",
     "尚未填写开发者信息。请点击“编辑开发者信息”进行填写。"),
    ("save", "Simpan", "Save", "保存"),
    ("cancel", "Batal", "Cancel", "取消"),
    ("close", "Tutup", "Close", "关闭"),
    ("col_no", "No", "No", "序号"),
    ("col_awb", "AWB", "AWB", "运单号"),
    ("col_reason", "Alasan", "Reason", "原因"),
    ("col_status", "Status", "Status", "状态"),
    ("col_note", "Catatan", "Note", "备注"),
    ("summary", "Total: %d | Siap: %d | Bermasalah: %d | Berhasil: %d",
     "Total: %d | Ready: %d | Problem: %d | Success: %d", "总计：%d | 待处理：%d | 有问题：%d | 成功：%d"),
    ("path_label", "Excel: %s | Foto: %s", "Excel: %s | Photos: %s", "Excel：%s | 照片：%s"),
    ("sel_hint", "Dipilih: %d baris × %d kolom — tekan Ctrl+C untuk menyalin",
     "Selected: %d rows × %d columns — press Ctrl+C to copy", "已选择：%d 行 × %d 列 — 按 Ctrl+C 复制"),
    ("copied", "Tersalin: %d baris × %d kolom.", "Copied: %d rows × %d columns.", "已复制：%d 行 × %d 列。"),
    ("copy_none", "Pilih sel dulu (klik, geser, atau klik judul kolom).",
     "Select cells first (click, drag, or click a column header).", "请先选择单元格（点击、拖动，或点击列标题）。"),
    ("err_title", "Kesalahan", "Error", "错误"),
    ("excel_title", "Excel", "Excel", "Excel"),
    ("warn_pick_excel", "Pilih file Excel dulu.", "Please select an Excel file first.", "请先选择 Excel 文件。"),
    ("err_excel_missing", "File Excel tidak ditemukan:\n%s\nPilih ulang file Excel.",
     "Excel file not found:\n%s\nPlease select the Excel file again.", "找不到 Excel 文件：\n%s\n请重新选择 Excel 文件。"),
    ("err_excel_read", "Gagal membaca Excel:\n%s\n\nJika file sedang terbuka di Excel, simpan salinannya lalu pilih salinan itu.",
     "Failed to read Excel:\n%s\n\nIf the file is open in Excel, save a copy and select that copy.",
     "读取 Excel 失败：\n%s\n\n如果文件正在 Excel 中打开，请另存一份副本后选择该副本。"),
    ("warn_no_rows", "Tidak ada AWB yang terbaca.\nPastikan AWB ada di kolom A, mulai baris 2 (baris 1 = judul).",
     "No AWB was read.\nMake sure AWB numbers are in column A, starting at row 2 (row 1 = header).",
     "未读取到任何运单号。\n请确认运单号在 A 列，从第 2 行开始（第 1 行为标题）。"),
    ("validate_fail", "Validasi gagal", "Validation failed", "验证失败"),
    ("validate_done", "Validasi selesai: %d AWB, %d siap, %d bermasalah.",
     "Validation done: %d AWB, %d ready, %d with problems.", "验证完成：%d 个运单，%d 个可处理，%d 个有问题。"),
    ("err_detail", "%s: %s\n\nRincian tersimpan di error.log (menu Berkas > Buka Folder Data).",
     "%s: %s\n\nDetails saved in error.log (File > Open Data Folder).",
     "%s：%s\n\n详细信息已保存在 error.log（文件 > 打开数据文件夹）。"),
    ("pw_missing", "Playwright belum terpasang:\n%s", "Playwright is not installed:\n%s", "尚未安装 Playwright：\n%s"),
    ("browser_title", "Browser", "Browser", "浏览器"),
    ("paused", "Dijeda setelah AWB yang sedang berjalan.", "Paused after the current AWB.", "将在当前运单处理完后暂停。"),
    ("resumed", "Dilanjutkan.", "Resumed.", "已继续。"),
    ("process_title", "Proses", "Process", "处理"),
    ("no_todo", "Tidak ada AWB yang perlu diproses.", "No AWB to process.", "没有需要处理的运单。"),
    ("ask_test_title", "Uji dulu?", "Test first?", "先测试？"),
    ("ask_test", "Jalankan uji untuk 5 AWB pertama saja?\n(Pilih Tidak untuk memproses semua %d AWB.)",
     "Run a test on the first 5 AWB only?\n(Choose No to process all %d AWB.)", "仅对前 5 个运单进行测试？\n（选择“否”将处理全部 %d 个运单。）"),
    ("ask_confirm_title", "Konfirmasi", "Confirm", "确认"),
    ("ask_confirm", "Proses %d AWB sekarang? Pastikan halaman Registrasi Retur sudah terbuka dan sudah login.",
     "Process %d AWB now? Make sure the Return Registration page is open and you are logged in.",
     "现在处理 %d 个运单？请确认退件登记页面已打开并已登录。"),
    ("processing", "Memproses %s (%d/%d)", "Processing %s (%d/%d)", "正在处理 %s (%d/%d)"),
    ("offline_stop", "Internet tidak pulih 5 menit. Proses dihentikan.", "Internet did not recover in 5 minutes. Stopped.",
     "网络 5 分钟内未恢复，已停止。"),
    ("stopped_err", "Berhenti: %s. Periksa halaman, lalu Mulai Proses lagi.", "Stopped: %s. Check the page, then Start again.",
     "已停止：%s。请检查页面后重新开始。"),
    ("needs_check", "AWB %s perlu pemeriksaan: %s. Proses dihentikan.", "AWB %s needs checking: %s. Stopped.",
     "运单 %s 需要检查：%s。已停止。"),
    ("batch_done", "Proses selesai/berhenti. Ekspor laporan jika perlu.", "Finished/stopped. Export the report if needed.",
     "处理已完成/已停止。如有需要请导出报告。"),
    ("export_title", "Simpan laporan di folder", "Save report in folder", "选择保存报告的文件夹"),
    ("report_title", "Laporan", "Report", "报告"),
    ("report_saved", "Tersimpan:\n%s", "Saved:\n%s", "已保存：\n%s"),
    ("diag", "Diagnostik: ", "Diagnostics: ", "诊断："),
    ("diag_fail", "Pemeriksaan gagal: %s", "Check failed: %s", "检查失败：%s"),
    ("check_update", "Cek Versi Terbaru...", "Check for Updates...", "检查最新版本..."),
    ("update_menu_new", "● Versi Baru Tersedia!", "● New Version Available!", "● 有新版本可用！"),
    ("update_settings", "Pengaturan Update...", "Update Settings...", "更新设置..."),
    ("update_repo", "Repo GitHub (pemilik/nama-repo):", "GitHub repo (owner/name):", "GitHub 仓库（所有者/名称）："),
    ("update_repo_hint", "Contoh: budi/jt-retur. Update diambil dari menu Releases di repo tersebut.",
     "Example: budi/jt-retur. Updates are taken from the Releases page of that repo.",
     "例如：budi/jt-retur。更新将从该仓库的 Releases 页面获取。"),
    ("update_auto", "Cek versi baru otomatis saat aplikasi dibuka", "Check for updates automatically at startup", "启动时自动检查新版本"),
    ("up_no_repo", "Repo update belum diisi. Isi dulu di Pengaturan > Pengaturan Update.",
     "Update repo is not set. Set it first in Settings > Update Settings.",
     "尚未设置更新仓库。请先在 设置 > 更新设置 中填写。"),
    ("up_bad_repo", "Format repo harus pemilik/nama-repo.", "Repo must look like owner/name.", "仓库格式应为 所有者/名称。"),
    ("up_checking", "Mengecek versi terbaru...", "Checking for updates...", "正在检查新版本..."),
    ("up_fail", "Tidak bisa mengecek versi terbaru (periksa internet):\n%s",
     "Could not check for updates (check your internet):\n%s", "无法检查新版本（请检查网络）：\n%s"),
    ("up_to_date", "Aplikasi Anda sudah versi terbaru (%s).", "Your app is up to date (%s).", "当前已是最新版本（%s）。"),
    ("up_new", "Versi baru tersedia: %s (versi Anda: %s)", "New version available: %s (yours: %s)", "有新版本：%s（当前：%s）"),
    ("up_notes", "Yang baru:", "What's new:", "更新内容："),
    ("up_install", "Unduh & Pasang", "Download & Install", "下载并安装"),
    ("up_open_page", "Buka Halaman Rilis", "Open Release Page", "打开发布页面"),
    ("up_later", "Nanti", "Later", "稍后"),
    ("up_downloading", "Mengunduh... %d%%", "Downloading... %d%%", "正在下载... %d%%"),
    ("up_done_confirm", "Unduhan selesai. Aplikasi akan ditutup dan dibuka ulang otomatis. Lanjutkan?",
     "Download complete. The app will close and reopen automatically. Continue?",
     "下载完成。程序将自动关闭并重新打开。是否继续？"),
    ("up_busy", "Proses AWB sedang berjalan. Update bisa dipasang setelah proses selesai/berhenti.",
     "An AWB batch is running. Install the update after it finishes/stops.", "正在处理运单。请在处理结束/停止后再安装更新。"),
    ("up_no_asset", "Rilis ini tidak memiliki file .exe untuk diunduh.", "This release has no .exe file to download.",
     "该发布版本没有可下载的 .exe 文件。"),
    ("up_dev_mode", "Aplikasi sedang berjalan dari kode Python, bukan EXE. Buka halaman rilis untuk mengunduh versi baru.",
     "The app is running from Python code, not an EXE. Open the release page to download the new version.",
     "程序正在以 Python 代码方式运行，而非 EXE。请打开发布页面下载新版本。"),
    ("up_dl_fail", "Unduhan gagal:\n%s", "Download failed:\n%s", "下载失败：\n%s"),
    ("up_saved", "Pengaturan update tersimpan.", "Update settings saved.", "更新设置已保存。"),
    ("up_avail_status", "Versi baru tersedia: %s. Buka Bantuan > Cek Versi Terbaru.",
     "New version available: %s. Open Help > Check for Updates.", "有新版本：%s。请打开 帮助 > 检查最新版本。"),
    ("saved_about", "Info pengembang tersimpan.", "Developer info saved.", "开发者信息已保存。"),
    ("st_ok", "BERHASIL", "SUCCESS", "成功"),
    ("st_fail", "GAGAL", "FAILED", "失败"),
    ("st_dup", "DUPLIKAT", "DUPLICATE", "重复"),
    ("st_todo", "BELUM DIPROSES", "NOT PROCESSED", "未处理"),
    ("st_check", "PERLU PEMERIKSAAN", "NEEDS CHECK", "需要检查"),
    ("st_reason_empty", "ALASAN KOSONG", "REASON EMPTY", "原因为空"),
    ("st_reason_unknown", "ALASAN TIDAK DIKENALI", "REASON NOT RECOGNIZED", "无法识别原因"),
    ("st_photo_missing", "FOTO TIDAK DITEMUKAN", "PHOTO NOT FOUND", "未找到照片"),
    ("st_cannot", "TIDAK DAPAT REGISTRASI RETUR", "CANNOT REGISTER RETURN", "无法登记退件"),
    ("note_photo_missing", "Foto AWB .jpg/.jpeg tidak ditemukan", "AWB photo .jpg/.jpeg not found", "未找到运单照片 .jpg/.jpeg"),
    ("note_dup", "AWB ganda di Excel", "Duplicate AWB in Excel", "Excel 中运单号重复"),
    ("note_done", "Sudah berhasil sebelumnya, dilewati", "Already successful before, skipped", "之前已成功，已跳过"),
    ("note_no_info", "Informasi paket tidak muncul", "Package info did not appear", "未显示包裹信息"),
]:
    _add(_k, _i, _e, _z)

# ---- v0.8.2: Alasan Retur, Laporan, animasi
for _k, _i, _e, _z in [
    ("rs_menu", "Alasan Retur...", "Return Reasons...", "退件原因..."),
    ("rs_title", "Alasan Retur: Pasangan Excel dan JMS", "Return Reasons: Excel to JMS pairs", "退件原因：Excel 与 JMS 配对"),
    ("rs_excel_col", "Alasan di Excel", "Reason in Excel", "Excel 中的原因"),
    ("rs_jms_col", "Pilihan di JMS", "JMS option", "JMS 选项"),
    ("rs_kw_col", "Kata kunci (mengandung tulisan)", "Keyword (contains text)", "关键词（包含文字）"),
    ("rs_pair", "Pasangkan  >>", "Pair  >>", "配对  >>"),
    ("rs_pairs", "Pasangan tersimpan", "Saved pairs", "已保存的配对"),
    ("rs_detect", "Deteksi dari Excel", "Detect from Excel", "从 Excel 检测"),
    ("rs_fetch", "Ambil pilihan dari website", "Get options from website", "从网站获取选项"),
    ("rs_import", "Impor...", "Import...", "导入..."),
    ("rs_export", "Ekspor...", "Export...", "导出..."),
    ("rs_add", "Tambah", "Add", "添加"),
    ("rs_edit", "Ubah", "Edit", "修改"),
    ("rs_delete", "Hapus", "Delete", "删除"),
    ("rs_paste", "Tempel dari Excel", "Paste from Excel", "从 Excel 粘贴"),
    ("rs_save", "Simpan", "Save", "保存"),
    ("rs_close", "Tutup", "Close", "关闭"),
    ("rs_saved", "Alasan retur tersimpan.", "Return reasons saved.", "退件原因已保存。"),
    ("rs_hint", "Pencocokan: alasan di Excel dianggap cocok bila MENGANDUNG kata kunci (huruf besar/kecil diabaikan). "
                "Bila beberapa cocok, dipakai kata kunci terpanjang. Keterangan di website tetap memakai tulisan asli Excel.",
     "Matching: an Excel reason matches when it CONTAINS the keyword (case-insensitive). If several match, the longest "
     "keyword wins. The website remark always uses the original Excel text.",
     "匹配方式：Excel 中的原因只要“包含”关键词即视为匹配（不区分大小写）。多个匹配时使用最长的关键词。网站备注始终使用 Excel 原文。"),
    ("rs_need_both", "Pilih satu alasan Excel (kiri) dan satu pilihan JMS (kanan) dulu.",
     "Select one Excel reason (left) and one JMS option (right) first.", "请先选择一个 Excel 原因（左）和一个 JMS 选项（右）。"),
    ("rs_no_excel", "Pilih file Excel dulu (menu Berkas).", "Choose an Excel file first (File menu).", "请先选择 Excel 文件（文件菜单）。"),
    ("rs_detected", "%d alasan berbeda ditemukan di Excel.", "%d different reasons found in Excel.", "在 Excel 中发现 %d 种不同的原因。"),
    ("rs_fetch_need", "Buka website J&T dan halaman Registrasi Retur dulu.",
     "Open the J&T website and the Return Registration page first.", "请先打开 J&T 网站和退件登记页面。"),
    ("rs_fetching", "Membaca pilihan dari website...", "Reading options from the website...", "正在从网站读取选项..."),
    ("rs_fetched", "%d pilihan JMS dibaca dari website.", "%d JMS options read from the website.", "已从网站读取 %d 个 JMS 选项。"),
    ("rs_fetch_fail", "Gagal membaca pilihan:\n%s", "Could not read options:\n%s", "读取选项失败：\n%s"),
    ("rs_kw_prompt", "Kata kunci (cukup sebagian tulisan):", "Keyword (part of the text is enough):", "关键词（输入部分文字即可）："),
    ("rs_del_confirm", "Hapus pasangan terpilih?", "Delete the selected pair(s)?", "删除所选配对？"),
    ("rs_import_ok", "Impor berhasil: %d pasangan.", "Import OK: %d pairs.", "导入成功：%d 个配对。"),
    ("rs_import_fail", "File tidak bisa dibaca:\n%s", "Could not read file:\n%s", "无法读取文件：\n%s"),
    ("rs_export_ok", "Pasangan diekspor ke:\n%s", "Pairs exported to:\n%s", "配对已导出到：\n%s"),
    ("rs_dup_warn", "Kata kunci '%s' sudah dipasangkan ke '%s'. Ganti?", "Keyword '%s' is already paired with '%s'. Replace?",
     "关键词“%s”已配对到“%s”。是否替换？"),
    ("rs_empty_box", "Jika alasan di Excel KOSONG", "When the Excel reason is EMPTY", "当 Excel 原因为空时"),
    ("rs_unknown_box", "Jika alasan di Excel TIDAK DIKENALI (tidak cocok pasangan mana pun)",
     "When the Excel reason is NOT RECOGNIZED (matches no pair)", "当 Excel 原因无法识别时（不匹配任何配对）"),
    ("rs_m_skip", "Lewati AWB ini (ditandai di tabel)", "Skip this AWB (marked in the table)", "跳过该运单（在表格中标记）"),
    ("rs_m_default", "Pakai alasan JMS default:", "Use default JMS reason:", "使用默认 JMS 原因："),
    ("rs_m_stop", "Berhenti dan tanya saya", "Stop and ask me", "停止并询问我"),
    ("rs_default_note", "Keterangan di website = nama alasan JMS default (untuk alasan kosong). Untuk alasan tidak dikenali, keterangan tetap tulisan Excel.",
     "Website remark = the default JMS reason name (for empty reasons). For unrecognized reasons the remark stays the Excel text.",
     "网站备注 = 默认 JMS 原因名称（原因为空时）。无法识别的原因，备注仍为 Excel 原文。"),
    ("rp_title", "Ekspor Laporan Excel", "Export Excel Report", "导出 Excel 报告"),
    ("rp_when", "Tanggal proses", "Processing date", "处理日期"),
    ("rp_today", "Hari ini", "Today", "今天"),
    ("rp_yesterday", "Kemarin", "Yesterday", "昨天"),
    ("rp_pick", "Pilih tanggal (boleh lebih dari satu)", "Pick dates (several allowed)", "选择日期（可多选）"),
    ("rp_all", "Semua", "All", "全部"),
    ("rp_count", "%s  (%d AWB)", "%s  (%d AWB)", "%s（%d 个运单）"),
    ("rp_only_excel", "Hanya AWB dari Excel yang sedang dipilih", "Only AWBs from the currently selected Excel",
     "仅限当前所选 Excel 中的运单"),
    ("rp_hide_belum", "Sembunyikan status BELUM DIPROSES", "Hide NOT PROCESSED status", "隐藏“未处理”状态"),
    ("rp_preview", "Isi laporan: %d AWB", "Report will contain: %d AWB", "报告将包含：%d 个运单"),
    ("rp_none", "Tidak ada data untuk pilihan ini.", "No data for this selection.", "所选条件下没有数据。"),
    ("rp_make", "Buat Laporan...", "Create Report...", "生成报告..."),
]:
    _add(_k, _i, _e, _z)

# ---- v0.9.0: Dadju (3 tab)
for _k, _i, _e, _z in [
    ("tab_retur", "Registrasi Retur", "Return Registration", "退件登记"),
    ("tab_pod", "Download POD", "Download POD", "下载 POD"),
    ("tab_print", "Print Resi", "Print Waybill", "打印运单"),
    ("tab_soon_title", "Fitur sedang disiapkan", "Feature in preparation", "功能准备中"),
    ("tab_pod_soon", "Tab ini akan mengunduh foto POD dari grup WhatsApp Web ke folder POD, dengan nama <AWB>.jpg.\n"
                     "Cara kerja manual admin akan dipelajari dulu, lalu fitur ini dibuat.",
     "This tab will download POD photos from a WhatsApp Web group into the POD folder as <AWB>.jpg.\n"
     "The admin's manual workflow will be studied first, then the feature will be built.",
     "此标签将从 WhatsApp Web 群组下载 POD 照片到 POD 文件夹，文件名为 <AWB>.jpg。\n先了解管理员的手动流程，再开发此功能。"),
    ("tab_print_soon", "Tab ini akan mencetak resi (waybill).\n"
                       "Cara kerja manual admin akan dipelajari dulu, lalu fitur ini dibuat.",
     "This tab will print waybills.\nThe admin's manual workflow will be studied first, then the feature will be built.",
     "此标签将打印运单。\n先了解管理员的手动流程，再开发此功能。"),
]:
    _add(_k, _i, _e, _z)

# ---- v0.10.0: tab Download POD + standar resi
for _k, _i, _e, _z in [
    ("st_bad_resi", "RESI TIDAK VALID", "INVALID WAYBILL", "运单号无效"),
    ("note_bad_resi", "Format resi tidak sesuai standar J&T", "Waybill format does not match the J&T standard", "运单号格式不符合 J&T 标准"),
    ("pod_hint", "Langkah: 1) Klik 'Buka Chrome WhatsApp' lalu login dan buka grup POD.  2) Pilih Excel resi (kolom A mulai A2) dan folder simpan.  "
                 "3) Klik 'Cek Excel', lalu 'Periksa WhatsApp', lalu 'Mulai'.",
     "Steps: 1) Click 'Open WhatsApp Chrome', log in and open the POD group.  2) Choose the waybill Excel (column A from A2) and the save folder.  "
     "3) Click 'Check Excel', then 'Check WhatsApp', then 'Start'.",
     "步骤：1) 点击“打开 WhatsApp Chrome”，登录并打开 POD 群。  2) 选择运单 Excel（A 列，从 A2 开始）和保存文件夹。  3) 依次点击“检查 Excel”“检查 WhatsApp”“开始”。"),
    ("pod_pick_excel", "Pilih Excel Resi", "Choose Waybill Excel", "选择运单 Excel"),
    ("pod_pick_folder", "Pilih Folder Simpan", "Choose Save Folder", "选择保存文件夹"),
    ("pod_check_excel", "Cek Excel", "Check Excel", "检查 Excel"),
    ("pod_open_chrome", "Buka Chrome WhatsApp", "Open WhatsApp Chrome", "打开 WhatsApp Chrome"),
    ("pod_check_wa", "Periksa WhatsApp", "Check WhatsApp", "检查 WhatsApp"),
    ("pod_start", "Mulai Unduh", "Start Download", "开始下载"),
    ("pod_stop", "Berhenti", "Stop", "停止"),
    ("pod_export", "Ekspor Laporan", "Export Report", "导出报告"),
    ("pod_diag", "Simpan Diagnosa", "Save Diagnostics", "保存诊断"),
    ("pod_reset_group", "Reset Grup", "Reset Group", "重置群组"),
    ("pod_group_label", "Grup terkunci: %s", "Locked group: %s", "已锁定群组：%s"),
    ("pod_group_none", "Grup belum dikunci (dikunci otomatis saat unduhan pertama)", "Group not locked yet (locks on first download)",
     "群组尚未锁定（首次下载时自动锁定）"),
    ("pod_pace", "Jeda antar resi:", "Pause between waybills:", "运单间隔："),
    ("pod_pace_fast", "Cepat (1,5 dtk)", "Fast (1.5 s)", "快 (1.5 秒)"),
    ("pod_pace_normal", "Normal (3 dtk)", "Normal (3 s)", "正常 (3 秒)"),
    ("pod_pace_slow", "Pelan (6 dtk)", "Slow (6 s)", "慢 (6 秒)"),
    ("pod_path", "Excel: %s   |   Folder: %s", "Excel: %s   |   Folder: %s", "Excel：%s   |   文件夹：%s"),
    ("pod_summary", "Total: %d | Diunduh: %d | Sudah ada: %d | Tidak ditemukan: %d | Gagal: %d | Tidak valid: %d | Belum: %d",
     "Total: %d | Downloaded: %d | Existing: %d | Not found: %d | Failed: %d | Invalid: %d | Pending: %d",
     "总计：%d | 已下载：%d | 已存在：%d | 未找到：%d | 失败：%d | 无效：%d | 待处理：%d"),
    ("pod_col_no", "No", "No", "序号"),
    ("pod_col_resi", "Resi", "Waybill", "运单号"),
    ("pod_col_status", "Status", "Status", "状态"),
    ("pod_col_note", "Keterangan", "Note", "备注"),
    ("pst_todo", "BELUM DIPROSES", "NOT PROCESSED", "未处理"),
    ("pst_ok", "DIUNDUH", "DOWNLOADED", "已下载"),
    ("pst_exist", "SUDAH ADA", "ALREADY EXISTS", "已存在"),
    ("pst_notfound", "PESAN TIDAK DITEMUKAN", "MESSAGE NOT FOUND", "未找到消息"),
    ("pst_fail", "GAGAL UNDUH", "DOWNLOAD FAILED", "下载失败"),
    ("pst_bad", "RESI TIDAK VALID", "INVALID WAYBILL", "运单号无效"),
    ("pst_dup", "DUPLIKAT", "DUPLICATE", "重复"),
    ("pod_need_excel", "Pilih Excel resi dulu.", "Choose the waybill Excel first.", "请先选择运单 Excel。"),
    ("pod_need_folder", "Pilih folder simpan dulu.", "Choose the save folder first.", "请先选择保存文件夹。"),
    ("pod_excel_empty", "Tidak ada resi di Excel (dibaca dari A2 ke bawah).", "No waybills in the Excel (read from A2 down).",
     "Excel 中没有运单号（从 A2 向下读取）。"),
    ("pod_excel_fail", "Gagal membaca Excel:\n%s", "Could not read the Excel:\n%s", "读取 Excel 失败：\n%s"),
    ("pod_excel_ok", "Excel dibaca: %d resi (valid %d, tidak valid %d, duplikat %d, sudah ada %d).",
     "Excel read: %d waybills (valid %d, invalid %d, duplicate %d, existing %d).",
     "已读取 Excel：%d 个运单（有效 %d，无效 %d，重复 %d，已存在 %d）。"),
    ("pod_running", "Proses Download POD masih berjalan.", "A POD download is still running.", "POD 下载仍在运行。"),
    ("pod_nothing", "Tidak ada resi yang perlu diunduh.", "No waybills left to download.", "没有需要下载的运单。"),
    ("pod_confirm", "Mulai mengunduh %d resi dari grup WhatsApp?\nPastikan grup POD sudah terbuka di Chrome WhatsApp.",
     "Start downloading %d waybills from the WhatsApp group?\nMake sure the POD group is open in WhatsApp Chrome.",
     "开始从 WhatsApp 群下载 %d 个运单？\n请确认 POD 群已在 WhatsApp Chrome 中打开。"),
    ("pod_done", "Download POD selesai.", "POD download finished.", "POD 下载完成。"),
    ("pod_chrome_opening", "Membuka Chrome WhatsApp...", "Opening WhatsApp Chrome...", "正在打开 WhatsApp Chrome..."),
    ("pod_chrome_ready", "Chrome WhatsApp siap. Login (scan QR) lalu buka grup POD.",
     "WhatsApp Chrome is ready. Log in (scan QR) and open the POD group.", "WhatsApp Chrome 已就绪。请登录（扫码）并打开 POD 群。"),
    ("pod_check_title", "Hasil periksa WhatsApp", "WhatsApp check result", "WhatsApp 检查结果"),
    ("pod_check_fail", "Pemeriksaan gagal:\n%s", "Check failed:\n%s", "检查失败：\n%s"),
    ("pod_diag_ok", "Diagnosa disimpan:\n%s\n\nKirim isi file itu ke Claude (hanya struktur halaman, bukan isi chat).",
     "Diagnostics saved:\n%s\n\nSend that file to Claude (page structure only, no chat content).",
     "诊断已保存：\n%s\n\n请把该文件发给 Claude（仅含页面结构，不含聊天内容）。"),
    ("pod_group_reset", "Kunci grup dihapus.", "Group lock cleared.", "群组锁定已清除。"),
    ("pod_report_ok", "Laporan tersimpan:\n%s", "Report saved:\n%s", "报告已保存：\n%s"),
]:
    _add(_k, _i, _e, _z)

_add("prt_hint", "Langkah: 1) Di tab Registrasi Retur klik 'Buka Website J&T' dan login.  2) Pilih Excel resi (kolom A mulai A2).  3) Klik 'Buka Halaman Management Retur'.  4) Coba dulu 'Uji Coba' (berhenti di pratinjau, tidak mencetak). Bila tombol Print tidak ditemukan otomatis, klik 'Kalibrasi Tombol Print'. Lalu 'Mulai Cetak'. Resi dicetak satu per satu sesuai urutan Excel.",
     "Steps: 1) In the Return Registration tab click 'Open J&T Website' and log in.  2) Pick the waybill Excel (column A from A2).  3) Click 'Open Management Retur'.  4) Try 'Test Run' first (stops at the preview, prints nothing), then 'Start Printing'. Waybills are printed one by one in Excel order.",
     "步骤：1）在退件登记页点“打开 J&T 网站”并登录。2）选择运单 Excel（A 列从 A2 起）。3）点“打开退件管理页”。4）先点“试运行”（停在预览，不打印），再点“开始打印”。按 Excel 顺序逐个打印。")
_add("prt_open_site", "Buka Website J&T", "Open J&T Website", "打开 J&T 网站")
_add("prt_site_login", "Chrome J&T dibuka. Login dulu secara manual, lalu klik 'Buka Halaman Management Retur'.",
     "J&T Chrome opened. Log in manually, then click 'Open Management Retur'.",
     "已打开 J&T Chrome。请先手动登录，再点“打开退件管理页”。")
_add("prt_no_worker", "Mesin browser (Playwright) tidak tersedia di aplikasi ini. Pasang ulang versi terbaru dari GitHub.",
     "Browser engine (Playwright) is not available in this app. Reinstall the latest version.",
     "此应用无法使用浏览器引擎 (Playwright)，请重新安装最新版本。")
_add("prt_fail_stop", "Proses dihentikan karena gagal berturut-turut.\n\n%s\n\nFile print_diagnosa.txt/png ada di Folder Data (menu Berkas).",
     "Stopped after repeated failures.\n\n%s\n\nSee print_diagnosa.txt/png in the Data Folder (File menu).",
     "连续失败，已停止。\n\n%s\n\n详情见数据文件夹中的 print_diagnosa.txt/png。")
_add("prt_open_page", "Buka Halaman Management Retur", "Open Management Retur", "打开退件管理页")
_add("prt_test", "Uji Coba (tanpa cetak)", "Test Run (no print)", "试运行（不打印）")
_add("prt_start", "Mulai Cetak", "Start Printing", "开始打印")
_add("prt_path", "Excel: %s", "Excel: %s", "Excel：%s")
_add("prt_summary", "Total: %d | Tercetak: %d | Uji coba OK: %d | Bermasalah: %d | Tidak valid/ganda: %d | Belum: %d",
     "Total: %d | Printed: %d | Test OK: %d | Problems: %d | Invalid/dup: %d | Pending: %d",
     "总计：%d | 已打印：%d | 试运行成功：%d | 有问题：%d | 无效/重复：%d | 待处理：%d")
_add("prt_excel_ok", "Excel dibaca: %d resi.", "Excel read: %d waybills.", "已读取 Excel：%d 个运单。")
_add("prt_opening", "Membuka halaman Management Retur...", "Opening Management Retur...", "正在打开退件管理页...")
_add("prt_page_ok", "Halaman Management Retur siap.", "Management Retur page ready.", "退件管理页已就绪。")
_add("prt_working", "Memproses %s ...", "Processing %s ...", "正在处理 %s ...")
_add("prt_confirm", "Cetak %d resi satu per satu?\nPastikan printer menyala dan plug-in cetak sudah terpasang.",
     "Print %d waybills one by one?\nMake sure the printer is on and the print plug-in is installed.",
     "逐个打印 %d 个运单？\n请确认打印机已开启且已安装打印插件。")
_add("prt_confirm_test", "Uji coba untuk %d resi pertama? Aplikasi berhenti di pratinjau dan TIDAK menekan Print.",
     "Test run for the first %d waybills? The app stops at the preview and does NOT press Print.",
     "对前 %d 个运单试运行？程序停在预览处，不会点击打印。")
_add("prt_done", "Print Resi selesai.", "Print Resi finished.", "运单打印完成。")
_add("prt_calib", "Kalibrasi Tombol Print", "Calibrate Print Button", "校准打印按钮")
_add("prt_calib_ask", "Buka pratinjau dulu: klik Print AWB di JMS sampai jendela 'Preview for Print' terbuka.\nLalu klik OK di sini, arahkan mouse ke tombol Print di toolbar pratinjau dan DIAMKAN 8 detik.",
     "Open the preview first: click Print AWB in JMS until 'Preview for Print' opens.\nThen click OK here, point the mouse at the Print button in the preview toolbar and HOLD STILL for 8 seconds.",
     "请先打开预览：在 JMS 点“Print AWB”直到出现“Preview for Print”窗口。\n然后点此处“确定”，把鼠标指向预览工具栏的 Print 按钮并保持不动 8 秒。")
_add("prt_calib_ok", "Tersimpan: tombol Print di pratinjau. Tutup pratinjau dengan tombol Close.", "Saved: Print button position in the preview. Close the preview with its Close button.", "已保存：预览中的 Print 按钮位置。请用 Close 关闭预览。")
_add("pod_foto_diag", "Simpan Diagnosa Foto", "Save Photo Diagnostics", "保存照片诊断")
_add("pod_foto_ask", "Buka grup POD dan cari satu resi sampai fotonya terlihat di layar.\n\nSaat ini foto di grup sudah JELAS?\n\nYa = foto sudah jelas\nTidak = foto masih buram / loading\nBatal = tidak jadi",
     "Open the POD group and search one waybill until its photo is on screen.\n\nIs the photo CLEAR right now?\n\nYes = clear\nNo = still blurry / loading\nCancel = abort",
     "请打开 POD 群组并搜索一个运单，让照片显示在屏幕上。\n\n现在照片是否已经清晰？\n\n是 = 已清晰\n否 = 仍模糊/加载中\n取消 = 放弃")
_add("pod_foto_ok", "Diagnosa foto disimpan (%s)\nCatatan ke-%s.\n\nLakukan sekali saat foto MASIH BURAM dan sekali saat SUDAH JELAS, lalu kirim file itu ke Claude (hanya struktur, bukan isi chat).",
     "Photo diagnostics saved (%s)\nEntry #%s.\n\nDo it once while the photo is STILL BLURRY and once when it is CLEAR, then send the file to Claude (structure only, no chat content).",
     "照片诊断已保存（%s）\n第 %s 条。\n\n请在照片仍模糊时和已清晰时各做一次，然后把文件发给 Claude（仅含结构，不含聊天内容）。")


# ---- v0.13.0: Dadju Retur, Tentang Pengembang
_add("dev_title", "Tentang Pengembang", "About the Developer", "关于开发者")
_add("dev_story_t", "Cerita singkat", "My story", "我的故事")
_add("dev_story",
     "Saya Ade Haryanto, seorang kurir/Sprinter J&T. Dalam pekerjaan sehari-hari mengantar paket, saya melihat bahwa proses administrasi retur yang dilakukan oleh admin cukup menyita banyak waktu, mulai dari mendaftarkan retur satu per satu, mengunduh foto POD, hingga mencetak resi secara berulang-ulang.\n\nDari kebutuhan nyata itulah Dadju Retur lahir. Aplikasi ini dirancang untuk mengotomatisasi proses Registrasi Retur, Download POD, dan Print Resi, sehingga pekerjaan administrasi menjadi lebih cepat, praktis, dan efisien.\n\nDadju Retur dibuat untuk mempermudah pekerjaan admin dan membantu menghemat waktu dalam menangani proses retur paket.\n\nNama Dadju diambil dari bahasa Bima, yaitu \"daju\", yang artinya malas.",
     "I am Ade Haryanto, a J&T Sprinter courier. While delivering parcels every day, I saw that the return paperwork done by admins takes a lot of time: registering returns one by one, downloading POD photos and printing waybills over and over.\n\nDadju Retur was born from that real need. It automates Return Registration, POD Download and Waybill Printing, making admin work faster, simpler and more efficient.\n\nDadju Retur is made to make the admin's job easier and save time when handling parcel returns.\n\nThe name Dadju comes from the Bima language: \"daju\", meaning lazy.",
     "我是 Ade Haryanto，J&T Sprinter 快递员。每天派送包裹时，我发现管理员处理退件文书非常耗时：逐个登记退件、下载 POD 照片、反复打印运单。\n\nDadju Retur 正是为了这个真实需求而诞生。它自动完成退件登记、POD 下载和运单打印，让行政工作更快、更简单、更高效。\n\nDadju Retur 旨在减轻管理员的工作，节省处理退件的时间。\n\nDadju 这个名字来自比马语 “daju”，意思是懒。")
_add("dev_about_brand", "Tentang aLeMaX", "About aLeMaX", "关于 aLeMaX")
_add("dev_desc",
     "aLeMaX merupakan identitas pengembangan perangkat lunak milik Ade Haryanto. Berfokus pada pembuatan aplikasi yang inovatif, praktis, efisien, dan mudah digunakan untuk membantu berbagai kebutuhan digital.",
     "aLeMaX is the software development identity of Ade Haryanto, focused on building innovative, practical, efficient and easy-to-use apps for many digital needs.",
     "aLeMaX 是 Ade Haryanto 的软件开发品牌，专注于开发创新、实用、高效且易用的应用，满足各种数字化需求。")
_add("dev_info_t", "Informasi", "Information", "信息")
_add("dev_from", "Asal", "From", "来自")
_add("dev_since", "Mulai membuat aplikasi sejak", "Building apps since", "开始开发应用")
_add("dev_type", "Jenis", "Type", "类型")
_add("dev_contact", "Kontak", "Contact", "联系")
_add("dev_wa", "Hubungi via WhatsApp", "Contact on WhatsApp", "通过 WhatsApp 联系")
_add("dev_mail", "Kirim Email", "Send Email", "发送邮件")
_add("dev_follow", "Ikuti aLeMaX", "Follow aLeMaX", "关注 aLeMaX")
_add("about_desc", "Aplikasi otomatisasi Registrasi Retur, Download POD, dan Print Resi untuk J&T JMS.",
     "Automation for Return Registration, POD Download and Waybill Printing on J&T JMS.",
     "用于 J&T JMS 的退件登记、POD 下载和运单打印自动化应用。")

# ---- v0.14.0: kartu ringkasan (tampilan B)
_add("card_total", "Total", "Total", "总计")
_add("card_ok", "Berhasil", "Succeeded", "成功")
_add("card_bad", "Bermasalah", "Problems", "有问题")
_add("card_wait", "Belum diproses", "Pending", "待处理")
_add("card_downloaded", "Diunduh", "Downloaded", "已下载")
_add("card_printed", "Tercetak", "Printed", "已打印")
_add("nav_report", "Laporan", "Reports", "报告")

# ---- v0.15.0
_add("btn_yes", "Ya", "Yes", "是")
_add("btn_no", "Tidak", "No", "否")
_add("btn_ok", "OK", "OK", "确定")
_add("nav_tutorial", "Tutorial", "Tutorial", "教程")
_add("tab_tutorial", "Tutorial", "Tutorial", "教程")
_add("view_hide_side", "Sembunyikan menu kiri", "Hide left menu", "隐藏左侧菜单")
_add("view_show_side", "Tampilkan menu kiri", "Show left menu", "显示左侧菜单")
_add("view_hide_cards", "Sembunyikan kartu", "Hide cards", "隐藏卡片")
_add("view_show_cards", "Tampilkan kartu", "Show cards", "显示卡片")
_add("view_hide_btns", "Sembunyikan tombol", "Hide buttons", "隐藏按钮")
_add("view_show_btns", "Tampilkan tombol", "Show buttons", "显示按钮")
_add("view_cards", "Kartu", "Cards", "卡片")
_add("view_btns", "Tombol", "Buttons", "按钮")
_add("rp_big", "Isi laporan (AWB)", "Report rows (AWB)", "报告行数（运单）")
_add("reset_chrome", "Atur Ulang Chrome", "Reset Chrome", "重置 Chrome")
_add("reset_chrome_ask", "Bot yang sedang berjalan akan dihentikan dan Chrome aplikasi ini ditutup paksa (Chrome pribadi Anda tidak disentuh). Setelah itu klik 'Buka Website J&T' lagi. Lanjutkan?",
     "Running bots will be stopped and this app's Chrome will be force-closed (your personal Chrome is untouched). Then click 'Open J&T Website' again. Continue?",
     "正在运行的机器人将被停止，本应用的 Chrome 将被强制关闭（不影响您个人的 Chrome）。然后请再次点击“打开 J&T 网站”。是否继续？")
_add("reset_chrome_done", "Chrome aplikasi sudah diatur ulang (%d proses diakhiri). Klik 'Buka Website J&T' untuk membuka lagi.",
     "App Chrome was reset (%d processes ended). Click 'Open J&T Website' to open it again.",
     "应用的 Chrome 已重置（结束 %d 个进程）。请点击“打开 J&T 网站”重新打开。")
_add("popup_before", "%d popup ditutup sebelum proses dimulai.", "%d popup(s) closed before starting.", "开始前已关闭 %d 个弹窗。")

_add("retry_periksa_warn",
     "AWB berstatus PERLU PEMERIKSAAN mungkin SUDAH tersimpan di JMS (hasil simpan belum jelas). "
     "Mengulangnya bisa membuat registrasi ganda. Periksa dulu di JMS (menu Management Retur).\n\nTetap ulangi?",
     "Waybills marked NEEDS CHECK may ALREADY be saved in JMS (the save result was unclear). "
     "Repeating them can create duplicate registrations. Check JMS first (Management Retur menu).\n\nRepeat anyway?",
     "状态为“需要检查”的运单可能已在 JMS 中保存(保存结果不明确)。重复处理可能造成重复登记。请先在 JMS(退件管理)中检查。\n\n仍要重试吗?")

_add("net_lost_wait", "Internet terputus saat memproses. Menunggu pemulihan (maks. 5 menit); AWB ini TIDAK dikirim ulang.",
     "Internet lost while processing. Waiting up to 5 minutes; this waybill will NOT be resubmitted.",
     "处理时网络中断。最多等待5分钟;此运单不会重复提交。")
_add("net_back_check", "Internet terputus lalu pulih: hasil simpan belum pasti, periksa AWB ini di JMS (Management Retur) sebelum diulang.",
     "Internet dropped and recovered: the save result is uncertain, check this waybill in JMS (Management Retur) before repeating.",
     "网络中断后已恢复:保存结果不确定,重复前请先在 JMS(退件管理)中检查此运单。")
_add("net_lost_check", "Internet terputus dan belum pulih setelah 5 menit: periksa koneksi, lalu periksa AWB ini di JMS sebelum diulang.",
     "Internet is still down after 5 minutes: check your connection, then check this waybill in JMS before repeating.",
     "5分钟后网络仍未恢复:请检查网络,并在重复前先在 JMS 中检查此运单。")

_add("up_no_sha", "Rilis ini tidak memuat sidik jari keamanan (SHA-256), jadi pembaruan otomatis dibatalkan demi keamanan. Halaman rilis akan dibuka: unduh file dari sana secara manual.",
     "This release has no security fingerprint (SHA-256), so the automatic update was cancelled for safety. The release page will open: download the file manually.",
     "此版本没有安全指纹(SHA-256),为安全起见已取消自动更新。将打开发布页面,请手动下载。")

# ---- v0.17.0: Format Resi, Mode Tahan Latar, Jendela Mengambang
for _k, _i, _e, _z in [
    ("rf_menu", "Format Resi...", "Waybill Format...", "运单号格式..."),
    ("rf_title", "Format Resi", "Waybill Format", "运单号格式"),
    ("rf_hint", "Atur nomor resi yang dianggap benar. Resi dari Excel dan JMS umumnya pasti benar, jadi mode bawaan tidak memeriksa awalan. "
                "Mode kedua berguna terutama untuk resi yang dibaca dari WhatsApp.",
     "Set which waybill numbers count as valid. Waybills from Excel and JMS are normally correct, so the default mode does not check prefixes. "
     "The second mode is mainly useful for waybills read from WhatsApp.",
     "设置哪些运单号视为有效。来自 Excel 和 JMS 的运单号通常是正确的，因此默认模式不检查前缀。第二种模式主要适用于从 WhatsApp 读取的运单号。"),
    ("rf_mode", "Mode", "Mode", "模式"),
    ("rf_mode_free", "Tidak mengenal awalan (bawaan)", "No prefix check (default)", "不检查前缀（默认）"),
    ("rf_mode_free_d", "Resi apa adanya diterima (spasi dirapikan, resi kosong ditolak). Di WhatsApp, resi dicari dengan pola umum: 2 huruf + 10 angka, atau 10 angka yang tidak diawali 0.",
     "Waybills are accepted as they are (spaces tidied, empty ones rejected). In WhatsApp, waybills are found with a general pattern: 2 letters + 10 digits, or 10 digits not starting with 0.",
     "运单号按原样接受（整理空格，拒绝空值）。在 WhatsApp 中按通用模式查找：2 个字母 + 10 位数字，或不以 0 开头的 10 位数字。"),
    ("rf_mode_strict", "Awalan diatur", "Prefixes set by me", "按设置的前缀"),
    ("rf_mode_strict_d", "Hanya resi dengan awalan di daftar yang diterima. Resi lain ditolak dengan keterangan 'Nomor resi salah'.",
     "Only waybills with a prefix from the lists are accepted. Others are rejected with the note 'Nomor resi salah' (wrong waybill number).",
     "只接受前缀在列表中的运单号，其他的会被拒绝并提示“Nomor resi salah”（运单号错误）。"),
    ("rf_letters", "Awalan huruf", "Letter prefixes", "字母前缀"),
    ("rf_letters_h", "2 huruf, diikuti tepat 10 angka (contoh JY1234567890).", "2 letters followed by exactly 10 digits (e.g. JY1234567890).", "2 个字母加 10 位数字（例如 JY1234567890）。"),
    ("rf_digits", "Awalan angka", "Digit prefixes", "数字前缀"),
    ("rf_digits_h", "Resi 10 angka, awalan 1-3 angka (sekarang 13).", "10-digit waybills, 1-3 digit prefix (now 13).", "10 位数字运单号，前缀 1-3 位（目前为 13）。"),
    ("rf_bad_prefix", "Awalan huruf harus 2 huruf (A-Z); awalan angka harus 1-3 angka.", "Letter prefixes must be 2 letters (A-Z); digit prefixes must be 1-3 digits.", "字母前缀必须为 2 个字母（A-Z）；数字前缀必须为 1-3 位数字。"),
    ("rf_add", "Tambah", "Add", "添加"),
    ("rf_del", "Hapus", "Delete", "删除"),
    ("rf_reset", "Kembalikan Bawaan", "Restore defaults", "恢复默认"),
    ("rf_reset_ask", "Kembalikan mode dan daftar awalan ke bawaan?", "Restore the mode and prefix lists to the defaults?", "将模式和前缀列表恢复为默认值？"),
    ("rf_test", "Kotak contoh resi", "Waybill test box", "运单号测试框"),
    ("rf_test_h", "Tempel satu atau banyak resi (dipisah spasi, koma, atau baris baru), lalu klik Periksa. Hasil dinilai menurut daftar awalan di atas.",
     "Paste one or more waybills (separated by spaces, commas or new lines), then click Check. Results follow the prefix lists above.",
     "粘贴一个或多个运单号（用空格、逗号或换行分隔），然后点击检查。结果按上面的前缀列表判断。"),
    ("rf_check", "Periksa", "Check", "检查"),
    ("rf_c_resi", "Resi", "Waybill", "运单号"), ("rf_c_res", "Hasil", "Result", "结果"), ("rf_c_note", "Keterangan", "Note", "说明"),
    ("rf_ok", "Sah", "Valid", "有效"), ("rf_bad", "Salah", "Invalid", "无效"),
    ("rf_add_this", "Tambahkan awalan ini", "Add this prefix", "添加此前缀"),
    ("rf_no_sug", "Pilih dulu resi yang salah di tabel. Awalan hanya bisa ditambahkan dari resi berbentuk 2 huruf + 10 angka atau 10 angka.",
     "First select an invalid waybill in the table. A prefix can only be added from a waybill shaped 2 letters + 10 digits, or 10 digits.",
     "请先在表格中选择无效的运单号。只能从“2 个字母 + 10 位数字”或“10 位数字”的运单号添加前缀。"),
    ("rf_add_ask", "Tambahkan awalan '%s' ke daftar yang diizinkan?", "Add the prefix '%s' to the allowed list?", "将前缀“%s”添加到允许列表？"),
]:
    _add(_k, _i, _e, _z)

for _k, _i, _e, _z in [
    ("keep_bg_menu", "Tahan di latar belakang", "Keep running in background", "后台保持运行"),
    ("keep_bg_on", "Tahan di latar belakang: HIDUP (bot tidak diperlambat Windows dan komputer tidak tidur saat bot bekerja).",
     "Keep running in background: ON (Windows will not slow the bots and the PC will not sleep while a bot works).",
     "后台保持运行：已开启（机器人工作时 Windows 不会降速，电脑也不会休眠）。"),
    ("keep_bg_off", "Tahan di latar belakang: MATI.", "Keep running in background: OFF.", "后台保持运行：已关闭。"),
    ("fl_on", "Jendela Mengambang", "Floating Window", "悬浮窗口"),
    ("fl_off", "Jendela Normal", "Normal Window", "恢复窗口"),
    ("fl_done_on", "Chrome dikecilkan di pojok kanan bawah dan selalu di atas. Bila tampilan situs terlalu sempit, tekan Ctrl dan minus di jendela Chrome sampai 50-67% (diingat Chrome).",
     "Chrome is now small, bottom-right and always on top. If the site looks too narrow, press Ctrl and minus in Chrome until 50-67% (Chrome remembers it).",
     "Chrome 已缩小到右下角并置顶。如果网页显示太窄，请在 Chrome 中按 Ctrl 加减号缩放到 50-67%（Chrome 会记住）。"),
    ("fl_done_off", "Chrome dikembalikan ke ukuran normal.", "Chrome is back to normal size.", "Chrome 已恢复正常大小。"),
    ("fl_none", "Jendela Chrome aplikasi tidak ditemukan. Buka Chrome-nya dulu.", "The app's Chrome window was not found. Open it first.", "未找到应用的 Chrome 窗口。请先打开。"),
]:
    _add(_k, _i, _e, _z)

# ---- Menu 4: POD → Retur (Tahap 1: Mode Uji Akurasi) ----
for _k, _i, _e, _z in [
    ("tab_podretur", "POD → Retur", "POD → Return", "POD → 退件"),
    ("m4_hint",
     "Uji Akurasi: pilih folder berisi subfolder TOLAK (penerima membalas atau memegang paket) dan TIDAK_BISA_DIHUBUNGI "
     "(hanya pesan kurir). Foto dibaca di komputer ini saja, tidak dikirim ke internet.",
     "Accuracy test: pick a folder with subfolders TOLAK (recipient replied or holds the parcel) and TIDAK_BISA_DIHUBUNGI "
     "(courier messages only). Photos are read on this computer only, never sent online.",
     "准确率测试：选择含 TOLAK（收件人回复或手持包裹）和 TIDAK_BISA_DIHUBUNGI（仅快递员消息）子文件夹的文件夹。照片仅在本机读取，不会上传。"),
    ("m4_pick", "Pilih Folder Uji", "Select Test Folder", "选择测试文件夹"),
    ("m4_start", "Mulai Uji", "Start Test", "开始测试"),
    ("m4_stop", "Hentikan Uji", "Stop Test", "停止测试"),
    ("m4_export", "Ekspor Laporan Excel", "Export Excel Report", "导出 Excel 报告"),
    ("m4_clear", "Ulangi dari Nol", "Start Over", "重新开始"),
    ("m4_check", "Cek Komponen", "Check Components", "检查组件"),
    ("m4_c_total", "Total foto", "Total photos", "照片总数"),
    ("m4_c_ok", "Benar", "Correct", "正确"),
    ("m4_c_bad", "Salah", "Wrong", "错误"),
    ("m4_c_chk", "Perlu periksa", "Need check", "待检查"),
    ("m4_col_no", "No", "No", "序号"),
    ("m4_col_file", "Berkas", "File", "文件"),
    ("m4_col_exp", "Seharusnya", "Expected", "应为"),
    ("m4_col_bot", "Hasil bot", "Bot result", "机器人结果"),
    ("m4_col_grade", "Penilaian", "Grade", "评定"),
    ("m4_col_why", "Bukti", "Evidence", "依据"),
    ("m4_col_sec", "Detik", "Sec", "秒"),
    ("m4_v_TOLAK", "Tolakan", "Refusal", "拒收"),
    ("m4_v_TIDAK", "Tidak bisa dihubungi", "Unreachable", "无法联系"),
    ("m4_v_PERIKSA", "Perlu periksa", "Needs check", "待检查"),
    ("m4_g_BENAR", "BENAR", "CORRECT", "正确"),
    ("m4_g_SALAH", "SALAH", "WRONG", "错误"),
    ("m4_g_PERIKSA", "PERIKSA", "CHECK", "待检查"),
    ("m4_g_wait", "BELUM", "PENDING", "待处理"),
    ("m4_ev_balasan", "Ada balasan penerima (sisi kiri)", "Recipient reply found (left side)", "发现收件人回复（左侧）"),
    ("m4_ev_celah", "Balasan ditemukan di sela pesan kurir", "Reply found between courier messages", "在快递员消息之间发现回复"),
    ("m4_ev_orang", "Foto penerima memegang paket", "Photo of the recipient holding the parcel", "收件人手持包裹的照片"),
    ("m4_ev_sepi", "Hanya pesan kurir, sisi kiri kosong", "Only courier messages, left side empty", "只有快递员消息，左侧为空"),
    ("m4_ev_isi-di-kiri", "Ada coretan di sisi kiri, ragu", "Something on the left side, unsure", "左侧有内容，不确定"),
    ("m4_ev_balasan-resi-lain", "Balasan untuk resi lain, periksa", "Reply belongs to another waybill, check", "回复属于其他运单，请检查"),
    ("m4_ev_panel-tak-dikenal", "Layar chat tidak dikenali", "Chat screen not recognised", "无法识别聊天界面"),
    ("m4_ev_gagal-baca", "Foto tidak bisa dibaca", "Photo could not be read", "无法读取照片"),
    ("m4_flt", "Tampilkan:", "Show:", "显示："),
    ("m4_f_all", "Semua", "All", "全部"),
    ("m4_f_bad", "Salah", "Wrong", "错误"),
    ("m4_f_chk", "Perlu periksa", "Need check", "待检查"),
    ("m4_f_ok", "Benar", "Correct", "正确"),
    ("m4_w_label", "Kecepatan analisis:", "Analysis speed:", "分析速度："),
    ("m4_w_1", "Hemat (1 proses)", "Light (1 process)", "节能（1 个进程）"),
    ("m4_w_2", "Seimbang (2 proses)", "Balanced (2 processes)", "均衡（2 个进程）"),
    ("m4_w_3", "Cepat (maks. 4 proses)", "Fast (max. 4 processes)", "快速（最多 4 个进程）"),
    ("m4_path", "Folder uji: %s", "Test folder: %s", "测试文件夹：%s"),
    ("m4_scan_none",
     "Folder ini tidak berisi subfolder TOLAK atau TIDAK_BISA_DIHUBUNGI berisi foto. Buat dua subfolder itu, isi dengan foto yang "
     "jawabannya sudah Anda ketahui, lalu pilih folder induknya.",
     "This folder has no TOLAK or TIDAK_BISA_DIHUBUNGI subfolder with photos. Create those two subfolders, fill them with photos "
     "whose answer you know, then select the parent folder.",
     "该文件夹中没有包含照片的 TOLAK 或 TIDAK_BISA_DIHUBUNGI 子文件夹。请创建这两个子文件夹，放入你已知答案的照片，然后选择它们的上级文件夹。"),
    ("m4_scan_ok",
     "Ditemukan %d foto di TOLAK dan %d foto di TIDAK_BISA_DIHUBUNGI (%d sudah punya hasil dari uji sebelumnya).",
     "Found %d photos in TOLAK and %d photos in TIDAK_BISA_DIHUBUNGI (%d already have results from an earlier test).",
     "在 TOLAK 中找到 %d 张照片，在 TIDAK_BISA_DIHUBUNGI 中找到 %d 张（其中 %d 张已有之前的结果）。"),
    ("m4_need_folder", "Pilih folder uji dulu.", "Select the test folder first.", "请先选择测试文件夹。"),
    ("m4_confirm",
     "Analisis %d foto di komputer ini? Foto tidak dikirim ke mana pun dan tidak diubah. Hasilnya disimpan, jadi foto yang sama "
     "tidak dianalisis dua kali.",
     "Analyse %d photos on this computer? Photos are not sent anywhere and are not changed. Results are saved, so the same "
     "photo is not analysed twice.",
     "在本电脑上分析 %d 张照片？照片不会被发送到任何地方，也不会被修改。结果会被保存，同一张照片不会重复分析。"),
    ("m4_running", "Uji Akurasi masih berjalan.", "The accuracy test is still running.", "准确率测试仍在运行。"),
    ("m4_nothing",
     "Semua foto sudah punya hasil. Tekan Ulangi dari Nol bila ingin menganalisis lagi.",
     "All photos already have results. Press Start Over to analyse again.",
     "所有照片都已有结果。如需重新分析，请按“重新开始”。"),
    ("m4_progress", "Menganalisis %d dari %d  ·  %s", "Analysing %d of %d  ·  %s", "正在分析 %d / %d  ·  %s"),
    ("m4_done", "Selesai: %d foto dianalisis.", "Finished: %d photos analysed.", "完成：已分析 %d 张照片。"),
    ("m4_stopped", "Dihentikan: %d dari %d foto selesai.", "Stopped: %d of %d photos done.", "已停止：完成 %d / %d 张。"),
    ("m4_fatal", "Pembaca foto tidak bisa dijalankan: %s", "The photo reader cannot run: %s", "无法运行照片读取组件：%s"),
    ("m4_export_ok", "Laporan tersimpan:\n%s", "Report saved:\n%s", "报告已保存：\n%s"),
    ("m4_export_none", "Belum ada hasil untuk diekspor.", "There are no results to export yet.", "还没有可导出的结果。"),
    ("m4_clear_ask",
     "Hapus semua hasil uji untuk folder ini dan mulai dari nol?",
     "Delete all test results for this folder and start over?",
     "删除此文件夹的所有测试结果并重新开始？"),
    ("m4_sum_none", "Belum ada hasil. Pilih folder uji lalu tekan Mulai Uji.",
     "No results yet. Select a test folder and press Start Test.", "还没有结果。请选择测试文件夹并按“开始测试”。"),
    ("m4_sum_head", "Hasil: %d dari %d foto dianalisis (rata-rata %s detik per foto).",
     "Result: %d of %d photos analysed (average %s seconds per photo).", "结果：已分析 %d / %d 张照片（平均每张 %s 秒）。"),
    ("m4_sum_cls",
     "%s (%d foto): benar %d, SALAH %d, periksa %d. Salah paling tinggi %s%% (95%%).",
     "%s (%d photos): correct %d, WRONG %d, check %d. Wrong at most %s%% (95%%).",
     "%s（%d 张）：正确 %d，错误 %d，待检查 %d。错误率最高 %s%%（95%%）。"),
    ("m4_sum_need",
     "Bukti <1%% salah: minimal %d foto per kelompok, semuanya benar. Sampai itu, tidak bisa dihubungi otomatis MATI.",
     "Proof of <1%% wrong: at least %d photos per group, all correct. Until then, automatic unreachable stays OFF.",
     "证明错误率低于 1%%：每组至少 %d 张且全部正确。在此之前，“无法联系”自动判定保持关闭。"),
    ("m4_comp_title", "Cek Komponen", "Check Components", "检查组件"),
    ("m4_comp_run", "Memeriksa komponen pembaca foto ...", "Checking the photo reader components ...", "正在检查照片读取组件 ..."),
    ("m4_open_data", "Buka Folder Data", "Open Data Folder", "打开数据文件夹"),
]:
    _add(_k, _i, _e, _z)

# ---- Menu 4, Tahap 2: bagian "Daftar Resi" (Excel + Input Resi Manual) ----
for _k, _i, _e, _z in [
    ("m4s_list", "Daftar Resi", "Resi List", "运单号列表"),
    ("m4s_uji", "Uji Akurasi", "Accuracy Test", "准确率测试"),
    ("m4l_c_total", "Total resi", "Total resi", "运单号总数"),
    ("m4l_c_valid", "Valid", "Valid", "有效"),
    ("m4l_c_bad", "Bermasalah", "Problem", "有问题"),
    ("m4l_c_done", "Sudah berhasil", "Already done", "已成功"),
    ("m4l_hint",
     "Isi daftar dari Excel atau ketik/tempel sendiri. Tiap resi diperiksa dengan aturan Menu Format Resi: valid, tidak valid, "
     "tidak lengkap, atau tidak terbaca. Hanya resi valid yang akan diproses, dan resi yang sudah BERHASIL diregistrasi "
     "dilewati. Daftar tersimpan otomatis dan bisa dipakai lagi.",
     "Fill the list from Excel or type/paste it yourself. Each resi is checked with the rules of the Resi Format menu: valid, "
     "invalid, incomplete or unreadable. Only valid resi will be processed, and resi already registered successfully are "
     "skipped. The list is saved automatically and can be reused.",
     "可从 Excel 导入，或自己输入/粘贴列表。每个运单号都按“运单号格式”菜单的规则检查：有效、无效、不完整或无法识别。"
     "只会处理有效的运单号，已成功登记的会被跳过。列表会自动保存，可重复使用。"),
    ("m4l_excel", "Pilih Excel Resi", "Select Resi Excel", "选择运单号 Excel"),
    ("m4l_manual", "Input Resi Manual", "Manual Resi Input", "手动输入运单号"),
    ("m4l_saved", "Daftar Tersimpan", "Saved Lists", "已保存的列表"),
    ("m4l_edit", "Ubah Resi", "Edit Resi", "修改运单号"),
    ("m4l_del", "Hapus Terpilih", "Delete Selected", "删除所选"),
    ("m4l_delbad", "Hapus yang Bermasalah", "Delete Problem Resi", "删除有问题的"),
    ("m4l_clear", "Kosongkan Daftar", "Empty the List", "清空列表"),
    ("m4l_export", "Ekspor Daftar Excel", "Export List to Excel", "导出列表到 Excel"),
    ("m4l_s_valid", "Valid", "Valid", "有效"),
    ("m4l_s_tidak_valid", "Tidak valid", "Invalid", "无效"),
    ("m4l_s_tidak_lengkap", "Tidak lengkap", "Incomplete", "不完整"),
    ("m4l_s_tidak_terbaca", "Tidak terbaca", "Unreadable", "无法识别"),
    ("m4l_f_all", "Semua", "All", "全部"),
    ("m4l_f_done", "Sudah berhasil", "Already done", "已成功"),
    ("m4l_col_no", "No", "No", "序号"),
    ("m4l_col_resi", "Resi", "Resi", "运单号"),
    ("m4l_col_state", "Keadaan", "Check result", "检查结果"),
    ("m4l_col_why", "Keterangan", "Note", "说明"),
    ("m4l_col_hist", "Riwayat", "History", "历史"),
    ("m4l_h_BERHASIL", "Sudah berhasil (dilewati)", "Already registered (skipped)", "已成功（跳过）"),
    ("m4l_active", "Daftar aktif: %s  ·  %d resi", "Active list: %s  ·  %d resi", "当前列表：%s  ·  %d 个运单号"),
    ("m4l_none", "Belum ada daftar. Pilih Excel Resi atau Input Resi Manual.",
     "No list yet. Select a Resi Excel or use Manual Resi Input.", "还没有列表。请选择运单号 Excel 或使用手动输入。"),
    ("m4l_sum",
     "%d resi siap diproses  ·  %d perlu diperiksa (tidak valid %d, tidak lengkap %d, tidak terbaca %d)  ·  "
     "%d sudah berhasil (dilewati)",
     "%d resi ready to process  ·  %d need checking (invalid %d, incomplete %d, unreadable %d)  ·  %d already done (skipped)",
     "%d 个待处理  ·  %d 个需检查（无效 %d，不完整 %d，无法识别 %d）  ·  %d 个已成功（跳过）"),
    ("m4l_pick_title", "Pilih berkas daftar resi", "Select the resi list file", "选择运单号列表文件"),
    ("m4l_ft", "Excel / CSV / TXT", "Excel / CSV / TXT", "Excel / CSV / TXT"),
    ("m4l_ft_all", "Semua berkas", "All files", "所有文件"),
    ("m4l_file_ok",
     "Berkas dibaca (kolom %s): %d resi, %d valid, %d bermasalah, %d ganda dibuang. Disimpan sebagai daftar \"%s\".",
     "File read (column %s): %d resi, %d valid, %d with problems, %d duplicates removed. Saved as list \"%s\".",
     "已读取文件（列 %s）：%d 个运单号，%d 个有效，%d 个有问题，已删除 %d 个重复。已保存为列表“%s”。"),
    ("m4l_others", " Kolom lain juga berisi resi (%s), tetapi hanya kolom %s yang dibaca.",
     " Other columns also contain resi (%s), but only column %s was read.",
     " 其他列也有运单号（%s），但只读取了第 %s 列。"),
    ("m4l_none_found", "Tidak ada resi yang bisa dikenali di berkas ini.", "No resi could be recognised in this file.",
     "此文件中没有可识别的运单号。"),
    ("m4l_xls", "Format .xls (Excel lama) tidak bisa dibaca. Buka di Excel, lalu Simpan Sebagai .xlsx.",
     "The old .xls format cannot be read. Open it in Excel and Save As .xlsx.",
     "无法读取旧的 .xls 格式。请在 Excel 中打开并另存为 .xlsx。"),
    ("m4l_read_err", "Berkas tidak bisa dibaca: %s", "The file could not be read: %s", "无法读取文件：%s"),
    ("m4l_manual_ok",
     "%d resi disimpan sebagai daftar \"%s\" (%d valid, %d bermasalah, %d ganda dibuang).",
     "%d resi saved as list \"%s\" (%d valid, %d with problems, %d duplicates removed).",
     "已将 %d 个运单号保存为列表“%s”（%d 个有效，%d 个有问题，已删除 %d 个重复）。"),
    ("m4l_add_ok", "%d resi ditambahkan ke daftar aktif (%d sudah ada di daftar).",
     "%d resi added to the active list (%d were already in it).", "已向当前列表添加 %d 个运单号（%d 个已存在）。"),
    ("m4l_need_list", "Belum ada daftar aktif. Buat dulu dengan Pilih Excel Resi atau Input Resi Manual.",
     "There is no active list. Create one first with Select Resi Excel or Manual Resi Input.",
     "还没有当前列表。请先用“选择运单号 Excel”或“手动输入运单号”创建。"),
    ("m4l_need_sel", "Pilih dulu satu atau beberapa baris resi di tabel.", "Select one or more resi rows in the table first.",
     "请先在表格中选择一行或多行运单号。"),
    ("m4l_need_one", "Pilih tepat satu baris resi untuk diubah.", "Select exactly one resi row to edit.",
     "请只选择一行运单号进行修改。"),
    ("m4l_edit_title", "Ubah Resi", "Edit Resi", "修改运单号"),
    ("m4l_edit_prompt", "Tulis resi yang benar untuk:\n%s", "Type the correct resi for:\n%s", "请输入正确的运单号，原为：\n%s"),
    ("m4l_edit_ok", "Resi diubah menjadi %s.", "Resi changed to %s.", "运单号已改为 %s。"),
    ("m4l_edit_merged", "%s sudah ada di daftar, jadi baris lama digabung (dibuang).",
     "%s is already in the list, so the old row was merged (removed).", "%s 已在列表中，旧的一行已合并（删除）。"),
    ("m4l_edit_extra", " %d resi tambahan ditambahkan di akhir daftar.", " %d extra resi were added at the end of the list.",
     " 另有 %d 个运单号添加到列表末尾。"),
    ("m4l_edit_fail", "Resi tidak diubah.", "The resi was not changed.", "未修改运单号。"),
    ("m4l_del_ask", "Hapus %d resi terpilih dari daftar?", "Delete the %d selected resi from the list?",
     "从列表中删除所选的 %d 个运单号？"),
    ("m4l_delbad_ask", "Hapus %d resi yang bermasalah (tidak valid, tidak lengkap, tidak terbaca) dari daftar?",
     "Delete the %d problem resi (invalid, incomplete, unreadable) from the list?",
     "从列表中删除 %d 个有问题的运单号（无效、不完整、无法识别）？"),
    ("m4l_delbad_none", "Tidak ada resi bermasalah di daftar.", "There are no problem resi in the list.",
     "列表中没有有问题的运单号。"),
    ("m4l_clear_ask", "Kosongkan daftar \"%s\" (%d resi)? Daftarnya tetap ada, isinya dihapus.",
     "Empty the list \"%s\" (%d resi)? The list stays, its contents are deleted.",
     "清空列表“%s”（%d 个运单号）？列表保留，内容被删除。"),
    ("m4l_deleted", "%d resi dihapus dari daftar.", "%d resi deleted from the list.", "已从列表中删除 %d 个运单号。"),
    ("m4l_export_none", "Daftar masih kosong, tidak ada yang diekspor.", "The list is empty, nothing to export.",
     "列表为空，没有可导出的内容。"),
    ("m4l_export_ok", "Daftar tersimpan:\n%s", "List saved:\n%s", "列表已保存：\n%s"),
    ("m4l_maybe", "Mungkin: %s", "Maybe: %s", "可能是：%s"),
    ("m4l_error", "Bagian Daftar Resi tidak bisa dibuka: %s", "The Resi List section could not be opened: %s",
     "无法打开运单号列表部分：%s"),
    ("m4l_man_title", "Input Resi Manual", "Manual Resi Input", "手动输入运单号"),
    ("m4l_man_hint",
     "Tempel (Ctrl+V) atau ketik daftar resi di kotak ini. Pemisahnya boleh Enter, spasi, koma, titik koma, tab, atau tanda "
     "petik. Resi yang sama otomatis dibuang satu. Maksimal %d resi sekali input.",
     "Paste (Ctrl+V) or type the resi list in this box. Separators can be Enter, space, comma, semicolon, tab or quotation "
     "marks. Duplicates are removed automatically, leaving one. At most %d resi per input.",
     "请在此框中粘贴（Ctrl+V）或输入运单号列表。分隔符可以是回车、空格、逗号、分号、制表符或引号。重复的运单号会自动只保留一个。"
     "每次最多 %d 个。"),
    ("m4l_man_count",
     "Ditemukan %d resi: %d valid, %d bermasalah  ·  %d ganda dibuang  ·  %d potongan teks diabaikan (bukan resi)",
     "Found %d resi: %d valid, %d with problems  ·  %d duplicates removed  ·  %d pieces of text ignored (not resi)",
     "找到 %d 个运单号：%d 个有效，%d 个有问题  ·  已删除 %d 个重复  ·  忽略 %d 段文字（不是运单号）"),
    ("m4l_man_over", "Terlalu banyak: %d resi (maksimal %d). Kurangi dulu sebelum menyimpan.",
     "Too many: %d resi (maximum %d). Reduce it before saving.", "数量过多：%d 个（最多 %d 个）。请先减少再保存。"),
    ("m4l_man_empty", "Belum ada resi. Tempel daftar di kotak di atas.", "No resi yet. Paste the list in the box above.",
     "还没有运单号。请把列表粘贴到上面的框中。"),
    ("m4l_man_paste", "Tempel dari Clipboard", "Paste from Clipboard", "从剪贴板粘贴"),
    ("m4l_man_tidy", "Rapikan", "Tidy Up", "整理"),
    ("m4l_man_dropbad", "Buang yang Bermasalah", "Remove Problem Resi", "去掉有问题的"),
    ("m4l_man_clearbox", "Bersihkan Kotak", "Clear the Box", "清空输入框"),
    ("m4l_man_name", "Nama daftar:", "List name:", "列表名称："),
    ("m4l_man_save", "Simpan sebagai Daftar Baru", "Save as New List", "保存为新列表"),
    ("m4l_man_append", "Tambahkan ke Daftar Aktif", "Add to Active List", "添加到当前列表"),
    ("m4l_man_close", "Tutup", "Close", "关闭"),
    ("m4l_man_clip_err", "Clipboard kosong atau bukan teks.", "The clipboard is empty or not text.", "剪贴板为空或不是文本。"),
    ("m4l_sv_title", "Daftar Tersimpan", "Saved Lists", "已保存的列表"),
    ("m4l_sv_hint",
     "Semua daftar tersimpan otomatis. Pilih satu daftar, lalu Buka Daftar Ini untuk melanjutkannya tanpa unggah ulang Excel.",
     "All lists are saved automatically. Select a list, then Open This List to continue with it without uploading the Excel "
     "again.",
     "所有列表都会自动保存。选择一个列表，点击“打开此列表”即可继续使用，无需重新上传 Excel。"),
    ("m4l_sv_c_name", "Nama", "Name", "名称"),
    ("m4l_sv_c_src", "Sumber", "Source", "来源"),
    ("m4l_sv_c_n", "Resi", "Resi", "运单号"),
    ("m4l_sv_c_ok", "Valid", "Valid", "有效"),
    ("m4l_sv_c_mod", "Diubah", "Changed", "修改时间"),
    ("m4l_sv_src_excel", "Excel", "Excel", "Excel"),
    ("m4l_sv_src_manual", "Manual", "Manual", "手动"),
    ("m4l_sv_open", "Buka Daftar Ini", "Open This List", "打开此列表"),
    ("m4l_sv_rename", "Ganti Nama", "Rename", "重命名"),
    ("m4l_sv_delete", "Hapus Daftar", "Delete List", "删除列表"),
    ("m4l_sv_none", "Belum ada daftar tersimpan.", "There are no saved lists yet.", "还没有已保存的列表。"),
    ("m4l_sv_pick", "Pilih satu daftar dulu.", "Select a list first.", "请先选择一个列表。"),
    ("m4l_sv_rename_prompt", "Nama baru untuk daftar ini:", "New name for this list:", "此列表的新名称："),
    ("m4l_sv_del_ask", "Hapus daftar \"%s\" (%d resi)? Tidak bisa dikembalikan.",
     "Delete the list \"%s\" (%d resi)? This cannot be undone.", "删除列表“%s”（%d 个运单号）？此操作无法撤销。"),
    ("m4l_sv_opened", "Daftar \"%s\" dibuka (%d resi).", "List \"%s\" opened (%d resi).", "已打开列表“%s”（%d 个运单号）。"),
    # alasan keadaan resi (kode dari resi.py)
    ("m4w_short_letters", "Kurang %d angka (harus 2 huruf + 10 angka)", "%d digits missing (must be 2 letters + 10 digits)",
     "缺少 %d 位数字（须为 2 个字母 + 10 位数字）"),
    ("m4w_short_digits", "Kurang %d angka (harus 10 angka)", "%d digits missing (must be 10 digits)",
     "缺少 %d 位数字（须为 10 位数字）"),
    ("m4w_short_prefix", "Huruf awalan kurang (harus 2 huruf + 10 angka)",
     "A prefix letter is missing (must be 2 letters + 10 digits)", "缺少前缀字母（须为 2 个字母 + 10 位数字）"),
    ("m4w_long_letters", "Kelebihan %d angka (harus 2 huruf + 10 angka)", "%d extra digits (must be 2 letters + 10 digits)",
     "多出 %d 位数字（须为 2 个字母 + 10 位数字）"),
    ("m4w_long_digits", "Kelebihan %d angka (harus 10 angka)", "%d extra digits (must be 10 digits)",
     "多出 %d 位数字（须为 10 位数字）"),
    ("m4w_phone_like", "Mirip nomor telepon, bukan resi", "Looks like a phone number, not a resi", "像电话号码，不是运单号"),
    ("m4w_prefix_letters", "Awalan huruf %s belum diizinkan", "The letter prefix %s is not allowed yet",
     "字母前缀 %s 尚未被允许"),
    ("m4w_prefix_digits", "Awalan angka %s belum diizinkan", "The digit prefix %s is not allowed yet",
     "数字前缀 %s 尚未被允许"),
    ("m4w_letters3", "Awalan huruf harus tepat 2 huruf", "The letter prefix must be exactly 2 letters",
     "字母前缀必须正好是 2 个字母"),
    ("m4w_bad_shape", "Bentuk nomor tidak dikenal", "Unrecognised number format", "无法识别的号码格式"),
    ("m4w_junk", "Ada karakter yang tidak terbaca: %s", "Unreadable characters: %s", "有无法识别的字符：%s"),
    ("m4w_ocr_like", "Ada huruf yang mirip angka (atau sebaliknya); mungkin %s",
     "Some letters look like digits (or the reverse); maybe %s", "有字母与数字相似（或相反）；可能是 %s"),
]:
    _add(_k, _i, _e, _z)
