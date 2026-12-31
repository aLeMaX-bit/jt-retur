"""Menu 4 "POD → Retur": mode FULL OTOMATIS (tanpa Tkinter, jadi bisa diuji tanpa tampilan).

Semi Otomatis (cara lama: Baca Grup → Masukkan ke Daftar Resi → Mulai Proses) TIDAK diubah. Full Otomatis adalah jalur
tersendiri yang memakai ulang bagian-bagian lama:

  WhatsApp (satu utas, satu halaman WA)     JMS (utas Playwright milik app.worker)        Analisis (utas biasa)
  ------------------------------------      ------------------------------------------    ---------------------
  baca grup bertahap / Standby         -->  cek kelayakan resi (m4_jms.check_batch)  -->  analisis foto
  unduh foto (wa_pod.PodBot), berkelompok   daftar retur (m4_run.register_batch)     <--  (m4_run.analyse_items)

Setiap resi yang ditemukan langsung masuk Daftar Resi + tabel Proses, langsung dicek di JMS; bila layak fotonya diunduh
dari WhatsApp, dianalisis, lalu didaftarkan. Pembacaan grup berlanjut tanpa menunggu resi lain selesai.

Pembagian sumber daya (jawaban untuk "dua bot sekaligus"):
  * halaman WhatsApp hanya dipegang SATU utas (baca grup, Standby, dan unduh bergantian di utas yang sama);
  * JMS hanya dipegang satu utas (cek dan daftar bergantian; pendaftaran didahulukan);
  * analisis foto di utas sendiri dengan jumlah pekerja sesuai pengaturan.
Status tiap resi tetap ditulis ke database pusat, jadi resi yang sudah BERHASIL tidak pernah diulang, dan pekerjaan yang
terputus bisa dilanjutkan.

Keselamatan (sama dengan bot lama): bot hanya membaca WhatsApp; hasil simpan yang tidak jelas ("cek") menghentikan
semuanya dan tidak diulang; popup yang tidak dikenal tidak diklik (bot menunggu dan mencoba lagi); internet putus atau
halaman JMS belum siap ditunggu, tidak ditebak."""
import os
import queue
import threading
import time

import core
import m4_ctl as CTL
import m4_jms as JMS
import m4_list as L
import m4_logic as ML
import m4_run as RUN
import m4_wa as W
import resi as R
from i18n import t

PUMP_MS = 250
JMS_BATCH = 5
RETRY_WAIT = 60.0              # detik, menunggu sebelum mencoba lagi (WhatsApp/JMS belum siap)
STANDBY_EVERY = 5.0            # detik antar pembacaan pesan baru
DL_BATCH_MIN = 2               # unduh dimulai bila sudah ada sekian resi layak...
DL_MAX_WAIT = 20.0             # ...atau sudah menunggu selama ini
MAX_ERR = 3                    # galat berturut-turut saat mendaftar sebelum semuanya berhenti
FATAL_TXT = "demi keamanan"

TERMINAL = (RUN.BERHASIL, RUN.TIDAK_BISA, RUN.CEK_JMS, RUN.PERIKSA, RUN.SUDAH_JMS, RUN.MENUNGGU)
DIAG_REUSE = 60.0              # detik: hasil periksa halaman yang baik dipakai ulang bila batch sebelumnya bersih
WAIT_POLL = 30.0               # detik antar pemeriksaan resi yang menunggu scan bermasalah


class WaPort:
    """Sambungan ke Chrome WhatsApp. Dibuat dan dipakai di SATU utas saja (aturan Playwright sync)."""

    def __init__(self, cfg, log, stop):
        self.cfg, self.log, self.stop = cfg, log, stop
        self.p = self.browser = self.page = None

    def open(self):
        from playwright.sync_api import sync_playwright
        import wa_pod
        self.p = sync_playwright().start()
        try:
            self.browser, self.page = wa_pod.attach(self.p, self.log)
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            if self.browser is not None:
                self.browser.close()          # hanya memutus sambungan; Chrome tetap terbuka
        except Exception:
            pass
        try:
            if self.p is not None:
                self.p.stop()
        except Exception:
            pass
        self.p = self.browser = self.page = None

    def scanner(self, rng):
        return W.Scanner(self.page, rng, self.stop, self.log)

    def watcher(self):
        return W.Watcher(self.page)

    def download(self, wa_items, on_item):
        import wa_pod
        c = self.cfg
        bot = wa_pod.PodBot(self.page, c["folder"], self.log, self.stop, c.get("jeda", 3.0), c.get("group", ""),
                            c.get("on_group"))
        bot.run(wa_items, on_item)


class AutoCtl:
    def __init__(self, app, ctl, port_factory=None, analyse=None):
        self.app, self.ctl = app, ctl
        self.st = app.m4_state
        self.port_factory = port_factory
        self.analyse = analyse                       # untuk uji: pengganti pembaca foto
        self.retry_wait, self.standby_every = RETRY_WAIT, STANDBY_EVERY
        self.dl_min, self.dl_wait = DL_BATCH_MIN, DL_MAX_WAIT
        self.running = False
        self.run_id = 0
        # penghubung ke layar: dipasang oleh tampilan SEBELUM start(); TIDAK boleh dihapus oleh _reset() tiap putaran
        self.on_found = None
        self.on_check = None             # fungsi(entri) untuk foto tanpa resi (Perlu Pemeriksaan)
        self._reset()

    # ------------------------------------------------------------------ keadaan
    def _reset(self):
        self.q = queue.Queue()
        self.chk_q, self.dl_q, self.an_q, self.reg_q = (queue.Queue() for _ in range(4))
        self._quit = threading.Event()
        self.known = set()
        self.sess = []                  # item yang dikerjakan putaran ini
        self.by = {}
        self.inflight = set()
        self.queued = set()
        self.attempts = {}
        self.fatal = ""
        self.scan_done = False
        self.wa_phase = ""              # "", "scan", "standby", "drain"
        self.wa_text = self.jms_text = ""
        self.jms_alive = self.wa_alive = self.an_alive = False
        self.found = self.skip_done = self.skip_list = 0
        self.nocap = 0
        self.range_text = ""
        self.last_say = 0.0
        self.refresh_due = False
        self.last_refresh = 0.0
        self.last_wait = 0.0
        self.cur_scanner = None
        self.on_list_changed = None
        self.nocap = 0                   # jumlah foto tanpa resi yang ditandai pada pembacaan ini
        self._pumping = False

    def busy(self):
        return self.running

    def standby_only(self):
        return not self.range_text

    # ------------------------------------------------------------------ mulai / henti
    def start(self, rng=None, standby=True):
        """rng: W.Range (baca rentang waktu) atau None (hanya Standby). standby: lanjut Standby sesudah rentang selesai."""
        if self.running:
            return False
        ctl = self.ctl
        ctl.stop_ev.clear()
        ctl.pause_ev.clear()
        self._reset()
        self.run_id += 1
        rid = self.run_id
        self.running = True
        self.rng, self.standby = rng, bool(standby or rng is None)
        self.range_text = rng.text() if rng is not None else ""
        try:
            ctl.prepare(touch=True)                  # daftar aktif + folder → item (hasil lama ikut dibawa)
        except Exception as e:
            CTL.log_error(e, "Full Otomatis (siapkan)")
        self.by = {it["awb"]: it for it in ctl.items}
        ctl.phase = "auto"
        self.app.running = True                      # JMS dipakai: registrasi lama dan Print tidak boleh berebut
        ctl.say(t("m4a_started", self.range_text or t("m4a_standby_only")))
        ctl.notify("state")
        ctl.notify("refresh")
        self.wa_phase = "scan" if rng is not None else "standby"
        self.wa_alive = self.an_alive = True
        self.jms_alive = True                        # dianggap hidup sampai pekerjaan JMS selesai atau dibatalkan
        threading.Thread(target=self._wa_main, args=(rid,), daemon=True).start()
        threading.Thread(target=self._an_main, args=(rid,), daemon=True).start()
        self._submit_jms(rid)
        self._schedule()
        return True

    def _submit_jms(self, rid):
        w = self.app.worker
        if w is None or ctl_automation(self.ctl) is None:
            self.jms_alive = False
            self.q.put(("fatal", t("m4r_no_worker")))
            return
        w.submit(lambda: self._jms_main(rid))

    def stop(self):
        self.ctl.stop()

    def stopped(self, rid=None):
        return self.ctl.stop_ev.is_set() or self._quit.is_set() or (rid is not None and rid != self.run_id)

    def _wait(self, secs, rid):
        end = time.time() + secs
        while time.time() < end:
            if self.stopped(rid):
                return False
            time.sleep(0.1 if secs < 5 else 0.25)
        return True

    def _pause_wait(self, rid):
        while self.ctl.pause_ev.is_set() and not self.stopped(rid):
            time.sleep(0.2)

    # ------------------------------------------------------------------ utas WhatsApp
    def _cfg(self):
        a = self.app

        def on_group(name):
            a.pod_group = name
            a.save_cfg()
        return {"folder": self.st.get("pod_folder", ""), "jeda": a.pod_state.get("jeda", 3.0),
                "group": a.pod_group, "on_group": on_group}

    def _mkport(self):
        log = lambda m: self.q.put(("log", m))
        if self.port_factory is not None:
            return self.port_factory(self._cfg(), log, self.ctl.stop_ev)
        return WaPort(self._cfg(), log, self.ctl.stop_ev)

    def _dl_due(self, finished_scan):
        n = self.dl_q.qsize()
        if not n:
            self._dl_since = None
            return False
        now = time.time()
        if getattr(self, "_dl_since", None) is None:
            self._dl_since = now
        return finished_scan or n >= self.dl_min or now - self._dl_since >= self.dl_wait

    def _wa_main(self, rid):
        port = None
        scanner = watcher = None
        self._dl_since = None
        try:
            while not self.stopped(rid):
                self._pause_wait(rid)
                if port is None:
                    try:
                        port = self._mkport()
                        port.open()
                    except Exception as e:
                        port = None
                        if FATAL_TXT in str(e):
                            self.q.put(("fatal", str(e)[:300]))
                            return
                        self.q.put(("wa_text", t("m4a_wa_wait", self._first(e), int(self.retry_wait))))
                        if not self._wait(self.retry_wait, rid):
                            break
                        continue
                    if scanner is not None:                      # sambung ulang: halaman baru, ingatan lama tetap
                        scanner.page = port.page
                    if watcher is not None:
                        watcher.page = port.page
                try:
                    if self.wa_phase == "scan":
                        scanner = self._scan_round(port, scanner, rid)
                        if self.wa_phase == "standby":
                            watcher = scanner.seed_watcher(port.watcher())
                    elif self.wa_phase == "standby":
                        if watcher is None:
                            watcher = port.watcher()
                            if not watcher.prime():
                                raise RuntimeError(t("m4a_group_closed"))
                        self._standby_round(port, watcher, rid)
                    else:                                        # "drain": hanya mengunduh yang tersisa
                        self._wait(0.5, rid)
                    if self.wa_phase != "scan" or (scanner is not None and scanner.finished):
                        fin = True
                    else:
                        fin = False
                    if self._dl_due(fin) and not self.stopped(rid):
                        self._download(port, rid)
                        if self.wa_phase == "scan" and scanner is not None and not scanner.finished:
                            scanner.reposition()
                except _Fatal as e:
                    self.q.put(("fatal", str(e)))
                    return
                except Exception as e:
                    if FATAL_TXT in str(e):
                        self.q.put(("fatal", str(e)[:300]))
                        return
                    CTL.log_error(e, "Full Otomatis (WhatsApp)")
                    self.q.put(("wa_text", t("m4a_wa_wait", self._first(e), int(self.retry_wait))))
                    try:
                        port.close()
                    except Exception:
                        pass
                    port = None
                    if not self._wait(self.retry_wait, rid):
                        break
        finally:
            try:
                if port is not None:
                    port.close()
            except Exception:
                pass
            self.wa_alive = False
            self.q.put(("wa_end",))

    @staticmethod
    def _first(e):
        return (str(e).splitlines() or [type(e).__name__])[0][:140]

    def _scan_round(self, port, scanner, rid):
        if scanner is None:
            scanner = port.scanner(self.rng)
            scanner.start()
        self.cur_scanner = scanner
        self._hook_wait(scanner)
        scanner.step()
        new = scanner.take_new()
        if new:
            self.q.put(("found", new))
        chk = scanner.take_check() if hasattr(scanner, "take_check") else []
        if chk:
            self.q.put(("found_check", chk))
        if scanner.finished:
            r = scanner.reason
            if r == W.STOP:
                return scanner
            if r in (W.NO_MAIN, W.NO_MSG):                       # grup belum terbuka: coba lagi, ingatan dibawa
                prev = scanner
                self.q.put(("wa_text", t("m4a_wa_wait", t("m4w_p_no_main") if r == W.NO_MAIN else t("m4w_p_no_msg"),
                                         int(self.retry_wait))))
                if not self._wait(self.retry_wait, rid):
                    return scanner
                nxt = port.scanner(self.rng)
                self._hook_wait(nxt)
                nxt.got, nxt.done_ids = prev.got, prev.done_ids
                nxt.start()
                return nxt
            if r == W.NO_STAMP:
                raise _Fatal(t("m4w_p_no_stamp"))
            self.scan_done = True
            self.q.put(("scan_end", scanner.reason, scanner.complete))
            self.wa_phase = "standby" if self.standby else "drain"
        else:
            rec = scanner.recovering() if hasattr(scanner, "recovering") else None
            old = scanner.seen.oldest().strftime("%d-%m %H:%M") if scanner.seen.oldest() else "-"
            if rec:
                self.q.put(("wa_text", t("m4a_scan_recover", old, rec[0], rec[1])))
            else:
                self.q.put(("wa_text", t("m4a_scanning", len(scanner.seen.m), old)))
        return scanner

    def _standby_round(self, port, watcher, rid):
        entries = watcher.poll()
        if entries is None:
            raise RuntimeError(t("m4a_group_closed"))
        if entries:
            self.q.put(("found", entries))
        chk = watcher.take_check() if hasattr(watcher, "take_check") else []
        if chk:
            self.q.put(("found_check", chk))
        self.scan_done = True
        self.q.put(("wa_text", t("m4a_standby_on")))
        end = time.time() + self.standby_every
        while time.time() < end and not self.stopped(rid):
            if self._dl_due(True):
                return
            time.sleep(0.25)

    def _download(self, port, rid):
        import wa_pod
        items = []
        while True:
            try:
                items.append(self.dl_q.get_nowait())
            except queue.Empty:
                break
        self._dl_since = None
        if not items:
            return
        wa_items = [{"urut": i, "resi": it["awb"], "status": wa_pod.ST_TODO, "note": ""} for i, it in enumerate(items, 1)]
        posted = set()

        def on_item(w):
            posted.add(w["resi"])
            self.q.put(("dl", w["resi"], w["status"], w.get("note", "")))
        self.q.put(("wa_text", t("m4a_downloading", len(items))))
        try:
            port.download(wa_items, on_item)
        except BaseException:
            for it in items:
                if it["awb"] not in posted:
                    self.dl_q.put(it)            # belum tersentuh: antre lagi (setelah WhatsApp siap kembali)
            raise

    # ------------------------------------------------------------------ utas analisis
    def _an_main(self, rid):
        try:
            workers = ML.worker_count(self.st.get("workers", 2))
            while not self.stopped(rid):
                try:
                    first = self.an_q.get(timeout=0.5)
                except queue.Empty:
                    continue
                batch = [first]
                while len(batch) < max(2, workers * 2):
                    try:
                        batch.append(self.an_q.get_nowait())
                    except queue.Empty:
                        break
                out = queue.Queue()
                RUN.analyse_items(batch, self.app.db, workers, self.ctl.stop_ev, out, analyse=self.analyse)
                while True:
                    try:
                        kind, val = out.get_nowait()
                    except queue.Empty:
                        break
                    if kind == "item":
                        self.q.put(("an", val))
                    elif kind == "fatal":
                        self.q.put(("fatal", str(val)[:300]))
                        return
        except Exception as e:
            CTL.log_error(e, "Full Otomatis (analisis)")
            self.q.put(("fatal", "%s: %s" % (type(e).__name__, str(e)[:200])))
        finally:
            self.an_alive = False

    # ------------------------------------------------------------------ utas JMS (di app.worker)
    def _jms_main(self, rid):
        a = self.app
        if rid != self.run_id:
            return                                  # pekerjaan basi (sudah dibatalkan / dimulai ulang)
        yielded = False
        self.q.put(("jms_text", ""))
        try:
            auto = ctl_automation(self.ctl)
            env = CTL._Env(a.worker, lambda m: self.q.put(("log", m)))
            tr = t
            reg_err = 0
            diag, diag_t = None, 0.0
            idle_t = time.time()
            while not self.stopped(rid):
                self._pause_wait(rid)
                kind, batch = self._next_batch()
                if not batch:
                    if self._others_waiting():       # menu lain (mis. Print Resi) menunggu giliran: mengalah, antre di belakang
                        yielded = True
                        self.q.put(("jms_text", t("m4a_yield")))
                        a.worker.submit(lambda: self._jms_main(rid))
                        return
                    if time.time() - idle_t > 20:
                        idle_t = time.time()
                        try:
                            env.settle_popups(1.0)
                        except Exception:
                            pass
                    time.sleep(0.4)
                    continue
                idle_t = time.time()
                need = CTL.PREFLIGHT if kind == "reg" else CTL.PREFLIGHT_CHECK
                try:
                    if diag is not None and time.time() - diag_t < DIAG_REUSE:
                        d = diag                     # batch sebelumnya bersih: halaman sama, tidak perlu diperiksa ulang
                    else:
                        d = a.worker.diagnose()
                    bad = [k for k in need if d.get(k) != "TERDETEKSI"]
                    if bad and d is diag:            # hasil lama tidak memenuhi: periksa ulang sungguhan
                        d = a.worker.diagnose()
                        bad = [k for k in need if d.get(k) != "TERDETEKSI"]
                    if not bad and d is not diag:
                        diag, diag_t = d, time.time()
                except Exception as e:
                    bad = [self._first(e)]
                    diag = None
                if bad:                              # bukan halaman Registrasi Retur / belum login: tunggu, jangan menebak
                    self._back(kind, batch)
                    lg = self._login_flow(rid)       # halaman login JMS (sesi habis)? bantu isi akun, minta geser puzzle
                    if lg is False:
                        break
                    if lg:
                        diag = None
                        continue
                    self.q.put(("jms_text", t("m4a_jms_wait", ", ".join(bad), int(self.retry_wait))))
                    if not self._wait(self.retry_wait, rid):
                        break
                    continue
                self.q.put(("jms_text", ""))
                common = dict(on_update=lambda it: self.q.put(("upd", it)), on_progress=lambda k, n: None,
                              factor=self.ctl.speed_factor(), exc_stop=auto.StopRun, exc_popup=auto.PopupBlocked, tr=tr)
                if kind == "reg":
                    res = RUN.register_batch(batch, a.db, env, self.ctl.stop_ev, self.ctl.pause_ev,
                                             auto_speed=(getattr(a, "speed_key", "") == "auto"), **common)
                else:
                    res = JMS.check_batch(batch, a.db, env, self.ctl.stop_ev, self.ctl.pause_ev, **common)
                    if res.get("stopped") == "error":
                        self._count_error(batch)
                self.q.put(("batch", kind, batch, res))
                stopped = res.get("stopped", "")
                if not hasattr(self, "session_t"):
                    self.session_t = time.time()
                if stopped:
                    diag = None                      # ada gangguan: periksa halaman lagi sebelum batch berikutnya
                if kind == "reg":
                    reg_err = reg_err + 1 if stopped == "error" else (0 if res.get("ok") or res.get("tidak_bisa") else reg_err)
                if stopped == "cek":
                    self.q.put(("fatal", t("m4a_fatal_cek")))
                    break
                if stopped == "error" and reg_err >= MAX_ERR:
                    self.q.put(("fatal", t("m4a_fatal_err", MAX_ERR)))
                    break
                if stopped in ("popup", "error", "offline"):
                    why = {"popup": t("m4r_stop_popup"), "error": t("m4r_stop_error"), "offline": t("m4r_stop_offline")}[stopped]
                    self.q.put(("jms_text", t("m4a_jms_retry", why, int(self.retry_wait))))
                    if not self._wait(self.retry_wait, rid):
                        break
                elif stopped == "stop":
                    break
        except Exception as e:
            CTL.log_error(e, "Full Otomatis (JMS)")
            self.q.put(("fatal", "%s: %s" % (type(e).__name__, str(e)[:200])))
        finally:
            if not yielded:                          # mengalah = pekerjaan ini disambung lagi nanti, belum selesai
                self.jms_alive = False
                self.q.put(("jms_end",))

    LOGIN_ALERT_EVERY = 30.0       # detik antar bunyi peringatan selama menunggu pengguna menggeser puzzle
    LOGIN_POLL = 2.0

    def _login_flow(self, rid):
        """Dipanggil di utas worker. None = bukan halaman login; True = sudah masuk lagi (lanjut); False = dihentikan.
        Bot mengisi akun tersimpan Chrome dan menekan Login, lalu membunyikan peringatan: puzzle geser dikerjakan
        PENGGUNA (bot tidak menyelesaikan verifikasi manusia)."""
        w = self.app.worker
        if not (hasattr(w, "login_state") and hasattr(w, "assist_login")):
            return None
        try:
            if w.login_state() != "login":
                return None
        except Exception:
            return None
        t0 = time.time()
        self._login_log("halaman login terdeteksi; sesi sebelumnya bertahan sekitar %s" % self._session_age())
        self.q.put(("alert", t("m4a_login_need")))
        r = "manual"
        for _ in range(2):
            try:
                r = w.assist_login()
            except Exception:
                r = "manual"
            if r == "clicked":
                break
            if not self._wait(2.0, rid):
                return False
        self._login_log("bantuan login: %s" % r)
        if r != "clicked":
            self.q.put(("jms_text", t("m4a_login_manual")))
        last_alert = time.time()
        while True:
            if not self._wait(self.LOGIN_POLL, rid):
                return False
            try:
                st = w.login_state()
            except Exception:
                continue
            if st != "login":
                break
            if time.time() - last_alert >= self.LOGIN_ALERT_EVERY:
                last_alert = time.time()
                self.q.put(("alert", t("m4a_login_wait" if r == "clicked" else "m4a_login_manual")))
        self._login_log("login berhasil setelah %d detik" % int(time.time() - t0))
        self.session_t = time.time()
        try:                                                   # pencatat latar tahu sesi baru mulai (tidak mencatat ganda)
            lw = getattr(self.app, "login_watch", None)
            if lw is not None:
                lw.state, lw.since = "ok", self.session_t
        except Exception:
            pass
        self.q.put(("log", t("m4a_login_done")))
        try:
            if hasattr(w, "goto_register"):
                w.goto_register()
            time.sleep(2.0)
            env_settle = getattr(w, "dismiss_popups", None)
            if env_settle:
                env_settle()
        except Exception:
            pass
        self.q.put(("jms_text", ""))
        return True

    def _session_age(self):
        s = getattr(self, "session_t", None)
        return "%d menit" % int((time.time() - s) / 60) if s else "tidak diketahui"

    def _login_log(self, msg):
        import loginlog
        loginlog.write(msg)

    def _others_waiting(self):
        """Ada pekerjaan lain menunggu di antrean Chrome JMS? (dipanggil hanya saat Full Otomatis menganggur)"""
        try:
            q = self.app.worker.q
            return not q.empty()
        except Exception:
            return False

    def _next_batch(self):
        """Pendaftaran didahulukan (menyelesaikan pekerjaan), baru cek (memberi bahan unduhan)."""
        for kind, qq in (("reg", self.reg_q), ("chk", self.chk_q)):
            batch = []
            while len(batch) < JMS_BATCH:
                try:
                    batch.append(qq.get_nowait())
                except queue.Empty:
                    break
            if batch:
                return kind, batch
        return "", []

    def _back(self, kind, batch):
        qq = self.reg_q if kind == "reg" else self.chk_q
        with qq.mutex:
            qq.queue.extendleft(reversed(batch))
            qq.not_empty.notify()

    def _count_error(self, batch):
        """Cek gagal karena galat: resi pertama yang belum terjawab dicatat; dua kali gagal = periksa manual."""
        for it in batch:
            if it["state"] == RUN.FOTO_HILANG and not it.get("elig"):
                n = self.attempts[it["awb"]] = self.attempts.get(it["awb"], 0) + 1
                if n >= 2:
                    it["state"], it["note"] = RUN.CEK_JMS, t("m4a_chk_gave_up")
                    RUN.save_row(self.app.db, it)
                    self.q.put(("upd", it))
                break

    # ------------------------------------------------------------------ utas utama
    def _schedule(self):
        if not self._pumping:
            self._pumping = True
            self.app.after(PUMP_MS, self.pump)

    def pump(self):
        self._pumping = False
        try:
            n = 0
            while n < 200:
                try:
                    msg = self.q.get_nowait()
                except queue.Empty:
                    break
                self._handle(msg)
                n += 1
            self._tick()
        except Exception as e:
            CTL.log_error(e, "Full Otomatis (pompa)")
        if self.running:
            self._schedule()

    def _handle(self, msg):
        kind = msg[0]
        if kind == "found":
            self._on_found(msg[1])
        elif kind == "found_check":
            self._on_check(msg[1])
        elif kind == "dl":
            self._on_dl(msg[1], msg[2], msg[3])
        elif kind == "an":
            self.queued.discard(msg[1]["awb"])
            self._route(msg[1])
            self.ctl.notify("item", msg[1])
        elif kind == "batch":
            self._on_batch(msg[1], msg[2], msg[3])
        elif kind == "upd":
            self.ctl.notify("item", msg[1])
            self._retire(msg[1])
        elif kind == "log":
            self.ctl.say(msg[1])
        elif kind == "wa_text":
            self.wa_text = msg[1]
        elif kind == "jms_text":
            self.jms_text = msg[1]
        elif kind == "alert":                        # perlu tindakan pengguna (mis. geser puzzle login): teks + bunyi + kedip taskbar
            self.jms_text = msg[1]
            try:
                import winutil
                winutil.alert(self.app)
            except Exception:
                pass
        elif kind == "scan_end":
            old = ""
            try:
                sc = self.cur_scanner
                o = sc.seen.oldest() if sc is not None else None
                old = o.strftime("%d-%m %H:%M") if o else ""
            except Exception:
                pass
            tail = ""
            try:
                sc = self.cur_scanner
                prog = sc.progress() if (sc is not None and hasattr(sc, "progress")) else None
                if prog is not None:
                    tail = " " + W.verdict(prog, self.rng)           # bukti jujur sampai mana bacaan terbukti
                    W.save_scan(self.app.db, self.rng, prog, "full", self.found)
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (titik bacaan)")
            if not tail and not msg[2]:
                tail = " " + (t("m4a_scan_stalled", old) if (msg[1] == W.TOP and old) else t("m4w_incomplete"))
            if self.nocap:
                tail += " " + t("m4w_nocap", self.nocap)
            self.ctl.say(t("m4a_scan_end", self.found) + tail)
        elif kind == "fatal":
            if not self.fatal:
                self.fatal = msg[1]
                self.ctl.stop_ev.set()
        # wa_end / jms_end: hanya membangunkan pompa

    def _retire(self, it):
        if it["state"] in TERMINAL:
            self.inflight.discard(it["awb"])
            self.queued.discard(it["awb"])

    def _hook_wait(self, scanner):
        """Sambungkan status hidup 'menunggu WhatsApp memuat' (sisa detik tiap detik) ke layar Full Otomatis."""
        if getattr(scanner, "on_wait", None) is None:
            scanner.on_wait = lambda stage, total, remaining, old: self.q.put(
                ("wa_text", t("m4w_waiting", stage, total, remaining, old)))

    def _on_check(self, entries):
        """Foto tanpa resi di caption: ditandai Perlu Pemeriksaan (tidak ditebak, tidak diproses)."""
        self.nocap += len(entries)
        if self.on_check:
            try:
                self.on_check(entries)
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (foto tanpa resi)")

    def _on_found(self, entries):
        db, ctl = self.app.db, self.ctl
        fresh, shown = [], []
        for e in entries:
            r = e["resi"]
            if r in self.known:
                continue
            shown.append(e)
            self.known.add(r)
            self.found += 1
            h = db.get(r)
            if h and core.is_done(h[0]):
                self.skip_done += 1
                continue
            fresh.append(r)
        if shown and self.on_found:
            try:
                self.on_found(shown)
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (tabel WhatsApp)")
        if not fresh:
            return
        newr = [r for r in fresh if r not in self.by]
        if newr:
            self._add_to_list(newr)
        for r in fresh:
            it = self.by.get(r)
            if it is None:
                continue
            if it["state"] in (RUN.FOTO_HILANG, RUN.BARU, RUN.SIAP, RUN.ALASAN):
                self.sess.append(it)
                self.inflight.add(r)
                self._route(it)
            else:
                self.skip_list += 1                  # sudah ada di daftar dengan hasil lain: tidak diganggu
        self.refresh_due = True

    def _add_to_list(self, resis):
        """Masukkan ke Daftar Resi aktif (atau buat daftar WhatsApp baru) lalu tambahkan item ke tabel Proses."""
        ctl = self.ctl
        act = ctl.active()
        text = "\n".join(resis)
        if act.id is not None:
            act.add_text(text)
        else:
            parsed = R.parse_text(text)
            act.create(L.default_name(L.SRC_WA), parsed, L.SRC_WA)
            self.st["list_id"] = act.id
            try:
                self.app.save_cfg()
            except Exception:
                pass
        items = RUN.plan(self.app.db, resis, self.st.get("pod_folder", ""))
        for it in items:
            it["urut"] = len(ctl.items) + 1
            RUN.save_row(self.app.db, it)
            ctl.items.append(it)
            self.by[it["awb"]] = it
        try:
            ctl.sig = ctl.signature()
        except Exception:
            pass
        if self.on_list_changed:
            try:
                self.on_list_changed()
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (muat ulang daftar)")

    def _route(self, it):
        awb, s = it["awb"], it["state"]
        if s in TERMINAL:
            self._retire(it)
            return
        if awb in self.queued:
            return
        if s == RUN.FOTO_HILANG:
            if it.get("dl_failed"):
                self.inflight.discard(awb)
                return
            self.queued.add(awb)
            (self.dl_q if it.get("elig") else self.chk_q).put(it)
        elif s == RUN.BARU and it["photo"]:
            self.queued.add(awb)
            self.an_q.put(it)
        elif s in (RUN.SIAP, RUN.ALASAN) and it["reason"]:
            self.queued.add(awb)
            self.reg_q.put(it)
        else:                                       # PERIKSA dan sejenisnya: menunggu admin
            self.inflight.discard(awb)

    def _on_batch(self, kind, batch, res):
        stop = res.get("stopped") == "stop"
        for it in batch:
            self.queued.discard(it["awb"])
            if it["state"] != RUN.MENUNGGU:
                try:
                    RUN.wait_remove(self.app.db, it["awb"])      # sudah punya hasil lain: tidak perlu dicek ulang
                except Exception:
                    pass
            if it["state"] in TERMINAL:
                self._retire(it)
            elif kind == "chk" and it["state"] == RUN.FOTO_HILANG and it.get("elig"):
                self._route(it)                     # layak → antre unduh
            elif not stop and not self.stopped():
                self._route(it)                     # belum terjawab: antre lagi
        if batch:
            self.ctl.notify("item", batch[-1])

    def _recheck_waiting(self):
        """Resi MENUNGGU SCAN BERMASALAH yang waktunya dicek ulang kembali ke antrean (hanya 'Cari' diulang, tidak pernah
        'Simpan'); yang menunggu lebih dari batas jam menjadi PERLU DIPERIKSA MANUAL."""
        db = self.app.db
        for awb, back, expired in RUN.wait_due(db):
            if awb in self.inflight or awb in self.queued:
                continue
            it = self.by.get(awb)
            if it is None:
                it = RUN.load_rows(db, [awb]).get(awb)
                if it is None:
                    RUN.wait_remove(db, awb)
                    continue
                self.by[awb] = it
            if it["state"] != RUN.MENUNGGU:
                RUN.wait_remove(db, awb)             # keadaan sudah berubah (mis. diproses menu lain)
                continue
            if it not in self.sess:
                self.sess.append(it)
            if expired:
                it["state"], it["note"] = RUN.CEK_JMS, t("m4a_wait_expired", RUN.WAIT_LIMIT_H)
                RUN.save_row(db, it)
                db.set(awb, it["urut"], it["reason"] or "", core.PERIKSA, it["note"])
                RUN.wait_remove(db, awb)
                self.ctl.notify("item", it)
                continue
            it["state"], it["note"] = back, ""
            if back == RUN.FOTO_HILANG:
                it["elig"] = False
            RUN.save_row(db, it)
            self.inflight.add(awb)
            self._route(it)
            self.ctl.notify("item", it)

    def _on_dl(self, awb, status, note):
        import wa_pod
        it = self.by.get(awb)
        if it is None:
            return
        self.queued.discard(awb)
        if status in (wa_pod.ST_OK, wa_pod.ST_EXIST):
            try:
                self.ctl._refresh_photo(it)
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (foto baru)")
                it["dl_failed"], it["note"] = True, "%s: %s" % (type(e).__name__, str(e)[:100])
            self._route(it)
        else:
            it["dl_failed"], it["note"] = True, note or status
            RUN.save_row(self.app.db, it)
            self.inflight.discard(awb)
        self.ctl.notify("item", it)

    # ------------------------------------------------------------------ status dan akhir
    def counts(self):
        c = dict(ok=0, tidak=0, periksa=0, cek=0, foto=0, sudah=0, tunggu=0, kerja=len(self.inflight))
        for it in self.sess:
            s = it["state"]
            if s == RUN.BERHASIL:
                c["ok"] += 1
            elif s == RUN.TIDAK_BISA:
                c["tidak"] += 1
            elif s == RUN.PERIKSA:
                c["periksa"] += 1
            elif s == RUN.CEK_JMS:
                c["cek"] += 1
            elif s == RUN.SUDAH_JMS:
                c["sudah"] += 1
            elif s == RUN.MENUNGGU:
                c["tunggu"] += 1
            elif s == RUN.FOTO_HILANG and it.get("dl_failed"):
                c["foto"] += 1
        return c

    def text(self):
        c = self.counts()
        base = t("m4a_status", self.found, c["ok"], c["kerja"], c["tidak"], c["periksa"] + c["cek"], c["foto"])
        more = t("m4a_status_extra", c["sudah"], c["tunggu"]) if (c["sudah"] or c["tunggu"]) else ""
        extra = " | ".join(x for x in (more, self.wa_text, self.jms_text) if x)
        return base + ((" | " + extra) if extra else "")

    def _tick(self):
        now = time.time()
        if self.running and now - self.last_say >= 1.0:
            self.last_say = now
            self.ctl.say(self.text())
            total = max(len(self.sess), 1)
            self.ctl.notify("prog", total - len(self.inflight), total)
        if self.refresh_due and now - self.last_refresh >= 1.5:
            self.refresh_due = False
            self.last_refresh = now
            self.ctl.notify("refresh")
        if not self.running:
            return
        if now - self.last_wait >= WAIT_POLL:
            self.last_wait = now
            try:
                self._recheck_waiting()
            except Exception as e:
                CTL.log_error(e, "Full Otomatis (cek ulang menunggu scan)")
        idle = (self.scan_done and self.wa_phase == "drain" and not self.inflight and self.q.empty()
                and all(x.empty() for x in (self.chk_q, self.dl_q, self.an_q, self.reg_q)))
        if idle and not self.fatal and not self.ctl.stop_ev.is_set():
            self._quit.set()
        if (self.ctl.stop_ev.is_set() or self._quit.is_set()) and not (self.wa_alive or self.an_alive or self.jms_alive):
            while True:                              # pesan terakhir (hasil batch yang baru selesai)
                try:
                    self._handle(self.q.get_nowait())
                except queue.Empty:
                    break
            self._finish()

    def _finish(self):
        ctl = self.ctl
        was_quit = self._quit.is_set() and not self.fatal and not ctl.stop_ev.is_set()
        self.running = False
        self.app.running = False
        ctl.phase = ""
        c = self.counts()
        if self.fatal:
            msg = t("m4a_end_fatal", self.fatal, c["ok"], c["tidak"], c["periksa"] + c["cek"])
        elif was_quit:
            msg = t("m4a_end_done", self.found, c["ok"], c["tidak"], c["periksa"] + c["cek"], c["foto"])
        else:
            msg = t("m4a_end_stop", self.found, c["ok"], c["tidak"], c["periksa"] + c["cek"], c["foto"])
        if self.nocap:
            msg += " " + t("m4w_nocap", self.nocap)
        ctl.say(msg)
        ctl.finish()
        if self.fatal:
            ctl.notify("alert", msg)


class _Fatal(Exception):
    pass


def ctl_automation(ctl):
    return ctl.automation


def get(app):
    a = app.m4_state.get("actl")
    if a is None:
        a = app.m4_state["actl"] = AutoCtl(app, CTL.get(app))
    return a
