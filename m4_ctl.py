"""Menu 4 "POD → Retur": pengendali "Proses dari folder foto" (tanpa Tkinter, jadi bisa diuji tanpa tampilan).

Pengendali hidup di app.m4_state["rctl"], sehingga proses tidak terputus saat tampilan dibangun ulang (ganti tema/bahasa).
Utas latar hanya menaruh pesan ke antrean; pesan diserap di utas utama (`pump`) lalu diteruskan ke tampilan yang terpasang.

Dua fase, dijalankan berurutan oleh tombol Mulai Proses (atau satu per satu oleh tombol lain):
  1) analisis foto: utas biasa, beberapa foto paralel, tanpa JMS;
  2) registrasi ke JMS: berjalan di utas Playwright milik app.worker, satu resi satu waktu, dengan aturan keselamatan bot
     lama (m4_run.register_batch).
"""
import os
import queue
import threading
import time

import core
import m4_jms as JMS
import m4_list as L
import m4_logic as ML
import m4_run as RUN
import resi as R
from i18n import t

PUMP_MS = 150
PUMP_MAX = 80
PREFLIGHT = ("waybill", "search", "reason", "attach_area", "save_new")    # elemen halaman yang wajib terdeteksi
PREFLIGHT_CHECK = ("waybill", "search")                                   # cek kelayakan hanya memakai pencarian
CRITICAL = ("popup", "cek", "error", "offline")                           # alasan berhenti yang perlu kotak pesan


def log_error(exc, where="Menu 4 Proses"):
    """Catat galat di error.log (folder data) tanpa menampilkan kotak pesan."""
    import traceback
    try:
        with open(os.path.join(core.DATA_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + where + "\n" +
                    "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)) + "\n")
    except Exception:
        pass


class _Env:
    """Menyambungkan register_batch ke bot Registrasi Retur lama (automation.Worker)."""

    def __init__(self, worker, log):
        self.w, self.log = worker, log

    def online(self):
        return self.w.online()

    def wait_online(self, log):
        return self.w.wait_online(log)

    def settle_popups(self, secs):
        return self.w.settle_popups(secs)

    def safe_point(self, stop):
        sp = getattr(self.w, "safe_point", None)         # bot JMS tiruan (uji) tidak punya titik aman
        return sp(stop) if sp else None

    def process(self, job, factor, log):
        return self.w.process_awb(job, factor, log)

    def search(self, awb, factor):
        return JMS.search_awb(self.w, awb, factor)


def get(app):
    """Pengendali milik app (dibuat sekali)."""
    rc = app.m4_state.get("rctl")
    if rc is None:
        rc = app.m4_state["rctl"] = RunCtl(app)
    return rc


class RunCtl:
    def __init__(self, app, speed_factor=None, automation_mod=None):
        self.app, self.st = app, app.m4_state
        self.speed_factor = speed_factor or getattr(app, "speed_factor", None) or (lambda: 1.0)
        self.automation = automation_mod
        if self.automation is None:
            try:
                import automation
                self.automation = automation
            except Exception:
                self.automation = None
        try:
            RUN.ensure_table(app.db)           # tabel m4_proses harus ada sebelum bagian Proses/Daftar Periksa dibuka
        except Exception as e:
            log_error(e, "Menu 4 Proses (tabel)")
        self.items = []
        self.sig = None
        self.q = queue.Queue()
        self.views = {}
        self.phase = ""                # "", "cek", "unduh", "analisis", "registrasi"
        self.reg = ""                  # "", "queued", "running"
        self.register_after = False
        self.limit = None
        self.stop_ev = self.st.setdefault("pstop", threading.Event())
        self.pause_ev = self.st.setdefault("ppause", threading.Event())
        self.last = ""
        self.prog = (0, 1)
        self.an_total = 0
        self.an_done = 0
        self.dl_done = 0
        self.analyse_flag = True
        self.check_on = True
        self.fetch_res = dict(layak=0, tidak=0, ok=0, gagal=0)
        self._pumping = False

    # ------------------------------------------------------------------ tampilan terpasang
    def attach(self, name, view):
        self.views[name] = view

    def notify(self, kind, *a):
        for v in list(self.views.values()):
            try:
                v.on_ctl(kind, *a)
            except Exception as e:      # tampilan yang sudah dihancurkan atau galat tampilan: jangan hentikan proses
                if "invalid command name" not in str(e) and "application has been destroyed" not in str(e):
                    log_error(e, "Menu 4 Proses (tampilan)")

    def say(self, msg):
        self.last = msg
        self.notify("say", msg)

    # ------------------------------------------------------------------ data
    def active(self):
        act = self.st.get("active")
        if act is None:
            act = self.st["active"] = L.ActiveList(self.app.db, self.st.get("list_id") or None)
        return act

    def resis(self):
        """Resi valid pada daftar aktif, menurut urutan daftar (yang sudah BERHASIL ikut: ditandai, tidak dikerjakan)."""
        act = self.active()
        return [it["resi"] for it in act.items if it["state"] == R.ST_VALID]

    def skipped(self):
        """Jumlah resi di daftar aktif yang BUKAN valid: tidak ikut diproses (perbaiki di Daftar Resi)."""
        return sum(1 for it in self.active().items if it["state"] != R.ST_VALID)

    def signature(self):
        act = self.active()
        return (act.id, tuple(self.resis()), self.st.get("pod_folder", ""))

    def stale(self):
        return self.sig != self.signature()

    def busy(self):
        return bool(self.phase)

    def other_busy(self):
        """Bot lain (Registrasi lama, Download POD, Print, Uji Akurasi) sedang berjalan? Kegiatan pengendali ini
        sendiri tidak dihitung."""
        a = self.app
        if self.st.get("wa_busy"):
            return True
        pod = a.pod_state.get("thread")
        if pod and pod.is_alive():
            return True
        if a.print_state.get("busy"):
            return True
        th = self.st.get("thread")
        if th and th.is_alive() and self.phase not in ("analisis", "unduh"):
            return True
        return bool(a.running and self.phase not in ("registrasi", "cek"))

    def prepare(self, touch=True):
        """Baca daftar aktif + folder foto dan susun rencana. touch=False: tabel pusat tidak ditulis."""
        act = self.active()
        try:
            act.refresh()
        except Exception as e:
            log_error(e)
        self.items = RUN.plan(self.app.db, self.resis(), self.st.get("pod_folder", ""), touch_awb=touch)
        self.sig = self.signature()
        self.notify("refresh")
        return RUN.summary(self.items)

    def summary(self):
        return RUN.summary(self.items)

    def folder_ok(self):
        f = self.st.get("pod_folder", "")
        return bool(f) and os.path.isdir(f)

    # ------------------------------------------------------------------ memulai
    def start(self, register=True, analyse=True, limit=None, fetch=False, check=True):
        """Mulai fase yang diminta. Pemanggil (tampilan) sudah memeriksa syarat dan meminta konfirmasi.
        fetch: resi tanpa foto lebih dulu dicek di JMS (check) lalu fotonya diunduh dari WhatsApp."""
        self.stop_ev.clear()
        self.pause_ev.clear()
        self.register_after = register
        self.limit = limit
        self.analyse_flag = analyse
        self.q = queue.Queue()
        self.an_done = 0
        self.fetch_res = dict(layak=0, tidak=0, ok=0, gagal=0)
        need = [it for it in self.items if it["state"] == RUN.FOTO_HILANG] if fetch else []
        if limit:
            need = need[:int(limit)]          # "Uji dulu": hanya sebanyak itu yang dicek dan diunduh
        if need:
            self.check_on = bool(check)
            self._start_fetch(need)
        else:
            self._go_analysis()
        self.notify("state")

    def _go_analysis(self):
        todo = [it for it in self.items if it["state"] == RUN.BARU and it["photo"]]
        self.an_total = len(todo)
        if self.analyse_flag and todo:
            workers = ML.worker_count(self.st.get("workers", 2))
            th = threading.Thread(target=RUN.analyse_items, args=(self.items, self.app.db, workers, self.stop_ev, self.q),
                                  daemon=True)
            self.st["thread"] = th
            self.phase = "analisis"
            self.prog = (0, len(todo))
            self.notify("prog", 0, len(todo))
            self.say(t("m4r_an_progress", 0, len(todo), ""))
            th.start()
            self._schedule()
        else:
            self._analysis_done("end", None)

    # ------------------------------------------------------------------ fase unduh dari WhatsApp (didahului cek JMS)
    def _start_fetch(self, need):
        if self.check_on:
            if self.app.worker is None or self.automation is None:
                self.say(t("m4r_no_worker"))
                self.notify("alert", t("m4r_no_worker"))
                self.finish()
                return
            self.phase = "cek"
            self.app.running = True
            q, total = self.q, len(need)
            self.prog = (0, total)
            self.notify("prog", 0, total)
            self.say(t("m4w_chk_start", total))
            self.app.worker.submit(lambda: self._chk_job(need, q))
            self._schedule()
        else:
            self._start_download(need)

    def _chk_job(self, todo, q):
        """Berjalan di utas Playwright (app.worker): hanya mencari resi di JMS, tidak menyimpan apa pun."""
        try:
            try:
                d = self.app.worker.diagnose()
            except Exception as e:
                q.put(("cfail", t("m4r_no_page", (str(e).splitlines() or [type(e).__name__])[0])))
                return
            bad = [k for k in PREFLIGHT_CHECK if d.get(k) != "TERDETEKSI"]
            if bad:
                q.put(("cfail", t("m4r_bad_page", ", ".join(bad))))
                return
            env = _Env(self.app.worker, lambda m: q.put(("log", m)))
            res = JMS.check_batch(
                todo, self.app.db, env, self.stop_ev, self.pause_ev,
                on_update=lambda it: q.put(("item", it)), on_progress=lambda k, n: q.put(("prog", k, n)),
                factor=self.speed_factor(), exc_stop=self.automation.StopRun, exc_popup=self.automation.PopupBlocked, tr=t)
            q.put(("cend", res))
        except Exception as e:
            log_error(e, "Menu 4 cek JMS")
            q.put(("cfail", "%s: %s" % (type(e).__name__, str(e)[:160])))
        finally:
            self.app.running = False

    def _chk_done(self, res):
        self.app.running = False
        self.fetch_res["layak"], self.fetch_res["tidak"] = res["layak"], res["tidak"]
        why = {"stop": t("m4r_stop_stop"), "popup": t("m4r_stop_popup"), "cek": t("m4r_stop_cek"),
               "error": t("m4r_stop_error"), "offline": t("m4r_stop_offline")}.get(res.get("stopped", ""), "")
        self.say(t("m4w_chk_end", res["layak"], res["tidak"], res["skipped"]) + (" " + why if why else ""))
        if res.get("stopped"):
            self.phase = ""
            self.finish()
            if res["stopped"] in CRITICAL:
                self.notify("alert", t("m4w_chk_end", res["layak"], res["tidak"], res["skipped"]) + " " + why)
            return
        self._start_download([it for it in self.items if it["state"] == RUN.FOTO_HILANG and it.get("elig")])

    def _chk_fail(self, msg):
        self.phase = ""
        self.app.running = False
        self.say(msg)
        self.finish()
        self.notify("alert", msg)

    def _start_download(self, todo):
        if not todo:
            self.say(t("m4w_dl_none"))
            self.phase = ""
            self._go_analysis()
            return
        self.phase = "unduh"
        total = len(todo)
        self.prog = (0, total)
        self.dl_done = 0
        self.notify("prog", 0, total)
        self.say(t("m4w_dl_start", total))
        by = {it["awb"]: it for it in todo}
        wa_items = [{"urut": i, "resi": it["awb"], "status": "BELUM DIPROSES", "note": ""} for i, it in enumerate(todo, 1)]
        q = self.q
        th = threading.Thread(target=self._dl_job, args=(wa_items, by, q), daemon=True)
        self.st["thread"] = th
        th.start()
        self._schedule()

    def _dl_job(self, wa_items, by, q):
        """Utas biasa: memakai bot Download POD lama (wa_pod.run_job): cari resi di grup, unduh foto jadi <RESI>.jpg."""
        try:
            import wa_pod

            def on_item(w):
                q.put(("dl", by[w["resi"]], w["status"], w.get("note", "")))

            def on_group(name):
                self.app.pod_group = name
                self.app.save_cfg()

            cfg = {"folder": self.st.get("pod_folder", ""), "jeda": self.app.pod_state.get("jeda", 3.0),
                   "group": self.app.pod_group, "on_group": on_group}
            wa_pod.run_job(cfg, wa_items, on_item, lambda m: q.put(("log", m)), self.stop_ev)
            q.put(("dend", None))
        except Exception as e:
            log_error(e, "Menu 4 unduh WhatsApp")
            q.put(("dfail", "%s: %s" % (type(e).__name__, str(e)[:200])))

    def _refresh_photo(self, it):
        """Foto baru ada di folder: susun ulang SATU resi (keadaan BARU) tanpa menyentuh resi lain."""
        new = RUN.plan(self.app.db, [it["awb"]], self.st.get("pod_folder", ""))[0]
        new["urut"] = it["urut"]
        RUN.save_row(self.app.db, new)
        it.clear()
        it.update(new)

    def _dl_item(self, it, status, note):
        import wa_pod
        self.dl_done += 1
        self.prog = (self.dl_done, self.prog[1])
        self.notify("prog", self.dl_done, self.prog[1])
        if status in (wa_pod.ST_OK, wa_pod.ST_EXIST):
            self._refresh_photo(it)
            if it["state"] == RUN.BARU:
                self.fetch_res["ok"] += 1
        else:
            it["note"] = note or status
            RUN.save_row(self.app.db, it)
            self.fetch_res["gagal"] += 1
        self.say(t("m4w_dl_item", self.dl_done, self.prog[1], it["awb"]))
        self.notify("item", it)

    def _dl_done(self, ok, msg=""):
        if self.phase != "unduh":
            return
        self.phase = ""
        r = self.fetch_res
        self.say(t("m4w_dl_end", r["ok"], r["gagal"]) if ok else msg)
        if not ok:
            self.finish()
            self.notify("alert", msg)
            return
        if self.stop_ev.is_set():
            self.finish()
            return
        self._go_analysis()

    def _schedule(self):
        if not self._pumping:
            self._pumping = True
            self.app.after(PUMP_MS, self.pump)

    def pump(self):
        self._pumping = False
        n = 0
        try:
            while n < PUMP_MAX:
                self._handle(self.q.get_nowait())
                n += 1
        except queue.Empty:
            pass
        except Exception as e:
            log_error(e)
        if self.phase == "analisis":
            th = self.st.get("thread")
            if th is not None and not th.is_alive() and self.q.empty():
                self._analysis_done("end", None)     # utas selesai tanpa pesan akhir (tidak seharusnya terjadi)
        if self.phase or not self.q.empty():
            self._schedule()

    def _handle(self, msg):
        kind = msg[0]
        if kind == "item":
            it = msg[1]
            if self.phase == "analisis":
                self.an_done += 1
                self.prog = (self.an_done, self.an_total)
                self.notify("prog", self.an_done, self.an_total)
                self.say(t("m4r_an_progress", self.an_done, self.an_total, os.path.basename(it.get("photo") or "")))
            self.notify("item", it)
        elif kind == "log":
            self.say(msg[1])
        elif kind == "prog":
            self.prog = (msg[1], msg[2])
            self.notify("prog", msg[1], msg[2])
        elif kind in ("end", "fatal"):
            self._analysis_done(kind, msg[1])
        elif kind == "cend":
            self._chk_done(msg[1])
        elif kind == "cfail":
            self._chk_fail(msg[1])
        elif kind == "dl":
            self._dl_item(msg[1], msg[2], msg[3])
        elif kind == "dend":
            self._dl_done(True)
        elif kind == "dfail":
            self._dl_done(False, msg[1])
        elif kind == "rend":
            self._reg_done(msg[1])
        elif kind == "rfail":
            self._reg_fail(msg[1])

    def finish(self):
        self.phase = ""
        self.notify("refresh")
        self.notify("state")

    # ------------------------------------------------------------------ akhir fase analisis
    def _analysis_done(self, kind, val):
        if self.phase != "analisis" and self.an_total:
            return                                  # sudah ditangani
        self.phase = ""
        S = RUN.summary(self.items)
        if kind == "fatal":
            self.say(t("m4_fatal", val))
            self.notify("alert", t("m4_fatal", val)[:600])
            self.finish()
            return
        if self.stop_ev.is_set():
            self.say(t("m4r_an_stopped", self.an_done, self.an_total))
            self.finish()
            return
        if self.register_after:
            self._start_register()
            return
        self.say(t("m4r_an_done", self.an_total, S["to_run"], S[RUN.PERIKSA]))
        self.finish()

    # ------------------------------------------------------------------ fase registrasi
    def runnable(self):
        return [it for it in self.items if it["state"] in RUN.RUNNABLE and it["reason"]]

    def _start_register(self):
        todo = self.runnable()
        if self.limit:
            todo = todo[:int(self.limit)]
        if not todo:
            S = RUN.summary(self.items)
            self.say(t("m4r_an_done", self.an_total, 0, S[RUN.PERIKSA]) if self.an_total else t("m4r_nothing_reg"))
            self.finish()
            return
        if self.app.worker is None or self.automation is None:
            self.say(t("m4r_no_worker"))
            self.notify("alert", t("m4r_no_worker"))
            self.finish()
            return
        self.phase, self.reg = "registrasi", "queued"
        self.app.running = True                    # supaya registrasi lama dan Print tidak berebut halaman yang sama
        q, total = self.q, len(todo)
        self.prog = (0, total)
        self.notify("prog", 0, total)
        self.say(t("m4r_reg_start", total))
        self.notify("state")
        self.app.worker.submit(lambda: self._reg_job(todo, q))
        self._schedule()

    def _reg_job(self, todo, q):
        """Berjalan di utas Playwright (app.worker)."""
        self.reg = "running"
        try:
            try:
                d = self.app.worker.diagnose()
            except Exception as e:
                msg = (str(e).splitlines() or [type(e).__name__])[0]
                q.put(("rfail", t("m4r_no_page", msg)))
                return
            bad = [k for k in PREFLIGHT if d.get(k) != "TERDETEKSI"]
            if bad:
                q.put(("rfail", t("m4r_bad_page", ", ".join(bad))))
                return
            env = _Env(self.app.worker, lambda m: q.put(("log", m)))
            res = RUN.register_batch(
                todo, self.app.db, env, self.stop_ev, self.pause_ev,
                on_update=lambda it: q.put(("item", it)), on_progress=lambda k, n: q.put(("prog", k, n)),
                factor=self.speed_factor(), auto_speed=(getattr(self.app, "speed_key", "") == "auto"),
                exc_stop=self.automation.StopRun if self.automation else (), exc_popup=self.automation.PopupBlocked if self.automation else (),
                tr=t)
            q.put(("rend", res))
        except Exception as e:
            log_error(e)
            q.put(("rfail", "%s: %s" % (type(e).__name__, str(e)[:160])))
        finally:
            self.app.running = False

    def _reg_done(self, res):
        self.phase, self.reg = "", ""
        self.app.running = False
        why = {"stop": t("m4r_stop_stop"), "popup": t("m4r_stop_popup"), "cek": t("m4r_stop_cek"),
               "error": t("m4r_stop_error"), "offline": t("m4r_stop_offline")}.get(res.get("stopped", ""), "")
        msg = t("m4r_reg_end", why, res["ok"], res["tidak_bisa"], res["cek"], res["skipped"]).strip()
        self.say(msg)
        self.finish()
        if res.get("stopped") in CRITICAL:
            self.notify("alert", msg)

    def _reg_fail(self, msg):
        self.phase, self.reg = "", ""
        self.app.running = False
        self.say(msg)
        self.finish()
        self.notify("alert", msg)

    # ------------------------------------------------------------------ kendali
    def pause(self):
        self.pause_ev.set()

    def resume(self):
        self.pause_ev.clear()

    def stop(self):
        self.stop_ev.set()
        self.pause_ev.clear()

    def on_kill(self, queue_cleared=False):
        """Matikan Bot: hentikan proses ini juga. Bila pekerjaan registrasi belum sempat jalan dan antrean worker
        dibersihkan, tutup sendiri supaya penanda `running` tidak tertinggal."""
        self.stop_ev.set()
        self.pause_ev.clear()
        if queue_cleared and self.reg == "queued":
            self.reg = ""
            self.app.running = False
            self.q.put(("rend", dict(ok=0, tidak_bisa=0, cek=0, skipped=0, done=0, stopped="stop")))
            self._schedule()

    # ------------------------------------------------------------------ Daftar Periksa
    def checks(self):
        """Item yang menunggu keputusan admin atau sudah dipilih tetapi belum didaftarkan."""
        return [it for it in self.items if it["state"] in (RUN.PERIKSA, RUN.ALASAN)]

    def _sync(self, awb):
        row = RUN.load_rows(self.app.db, [awb]).get(awb)
        if not row:
            return
        for it in self.items:
            if it["awb"] == awb:
                it.update(row)
                break

    def can_edit(self):
        return self.phase != "registrasi"

    def apply_reason(self, awbs, dropdown):
        """Admin memberi alasan JMS pada resi terpilih. Mengembalikan jumlah yang berhasil."""
        n = 0
        for a in awbs:
            if RUN.admin_set_reason(self.app.db, a, dropdown):
                self._sync(a)
                n += 1
        self.notify("refresh")
        return n

    def accept_suggestion(self, awbs):
        """Pakai usulan bot (hanya untuk resi yang bot punya usulan). Mengembalikan (diterima, dilewati)."""
        ok = skip = 0
        for a in awbs:
            it = next((x for x in self.items if x["awb"] == a), None)
            sug = RUN.suggestion(it["decision"]) if it else ""
            if it and sug and RUN.admin_set_reason(self.app.db, a, sug):
                self._sync(a)
                ok += 1
            else:
                skip += 1
        self.notify("refresh")
        return ok, skip

    def undo_reason(self, awbs):
        n = 0
        for a in awbs:
            if RUN.admin_clear(self.app.db, a):
                self._sync(a)
                n += 1
        self.notify("refresh")
        return n

    # ------------------------------------------------------------------ ulangi yang gagal
    def failed(self):
        return [it for it in self.items if it["state"] in RUN.TERMINAL_FAIL]

    def reset_failed(self):
        n = RUN.reset_failed(self.app.db, self.items)
        self.notify("refresh")
        return n
