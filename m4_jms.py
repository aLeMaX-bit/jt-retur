"""Menu 4 "POD → Retur": cek kelayakan resi di JMS SEBELUM foto diunduh dari WhatsApp (tanpa Tkinter).

Memakai langkah "cari resi" yang sama dengan bot Registrasi Retur lama (automation.Worker.process_awb, tidak diubah):
isi No. Waybill, tekan Cari, tunggu informasi paket. Bila informasi muncul, resi layak dan formulir DIKOSONGKAN lagi
(tidak ada yang disimpan). Bila tidak muncul, resi dicatat TIDAK DAPAT REGISTRASI RETUR beserta teks notifikasi JMS dan
fotonya tidak diunduh. Keputusan layak/tidak layak persis sama dengan yang dipakai saat registrasi.
"""
import time

import core
import jmstoast
import registry
import i18n
import m4_run as RUN


def search_awb(w, awb, factor=1.0):
    """Berjalan di utas Playwright (w = automation.Worker). Mengembalikan (layak: bool, catatan, detik)."""
    import automation
    sel = automation.SEL
    p = w._page()
    w.ensure_no_popup()
    wb = p.locator(sel["waybill"]).first
    w.retry(lambda: wb.fill(awb, timeout=4000))
    w.dismiss_popups()
    w.mark_toasts()
    t0 = time.time()
    w.retry(lambda: p.locator(sel["search"]).first.click(timeout=4000))
    found, why = False, ""
    for i in range(int(12 / 0.2)):
        time.sleep(0.2)
        if i % 5 == 4:
            w.dismiss_popups()
        if w.has_info():
            found = True
            break
        why = w.error_toast()
        if why:
            time.sleep(0.4)
            found = w.has_info()
            break
    elapsed = time.time() - t0
    w.clear_form()                                   # pemeriksaan saja: tidak ada yang disimpan
    if not w.form_empty():
        raise automation.StopRun("Formulir tidak bisa dikosongkan, hentikan dan periksa manual.")
    if found:
        return True, "", elapsed
    return False, "Informasi paket tidak muncul" + (" (%s)" % why if why else ""), elapsed


def check_batch(items, db, env, stop, pause, on_update=None, on_progress=None, factor=1.0,
                exc_stop=(), exc_popup=(), tr=None):
    """Periksa kelayakan `items` (berkeadaan FOTO_HILANG) satu per satu. env: online(), wait_online(log),
    settle_popups(secs), search(awb, factor) -> (layak, catatan, detik), log(pesan).
    Layak: it["elig"] = True (keadaan tidak berubah). Tidak layak: keadaan TIDAK_BISA + tabel pusat. Resi yang sudah
    BERHASIL di tabel pusat dilewati. Internet putus ditunggu; popup tak tertutup, formulir tak bisa dikosongkan atau galat
    menghentikan putaran. Mengembalikan dict(layak, tidak, skipped, stopped)."""
    tr = tr or i18n.t
    res = dict(layak=0, tidak=0, skipped=0, stopped="")
    log = env.log
    try:
        n0 = env.settle_popups(3.0)
        if n0:
            log(tr("popup_before", n0))
    except Exception:
        pass
    total = len(items)
    reg_seen: dict = {}
    for k, it in enumerate(items, 1):
        while pause.is_set() and not stop.is_set():
            time.sleep(0.2)
        if stop.is_set():
            res["stopped"] = "stop"
            break
        sp = getattr(env, "safe_point", None)
        blk = sp(stop.is_set) if sp else None                 # penyegaran JMS berkala (bila diminta) di antara dua resi
        if blk:
            res["stopped"] = "popup"
            log(blk)
            break
        h = db.get(it["awb"])
        if h and core.is_done(h[0]):
            if h[0] == core.SUDAH_JMS:
                it["state"], it["note"] = RUN.SUDAH_JMS, RUN.NOTE_JMS_DONE
            else:
                it["state"], it["note"] = RUN.BERHASIL, RUN.NOTE_DONE
            RUN.save_row(db, it)
            res["skipped"] += 1
            if on_update:
                on_update(it)
            continue
        rg = registry.ACTIVE
        if rg is not None and rg.active():               # registry bersama: sudah didaftarkan komputer lain? (tanpa klaim)
            if it["awb"] not in reg_seen:
                grp = [x["awb"] for x in items[k - 1:] if x["awb"] not in reg_seen][:registry.CHUNK]
                got = rg.check(grp, claim=False)
                for a in grp:
                    reg_seen[a] = got.get(a, "")
            if reg_seen.get(it["awb"]) == "DONE":
                it["state"], it["note"] = RUN.SUDAH_JMS, tr("reg_note_done")
                RUN.save_row(db, it)
                db.set(it["awb"], it["urut"], it["reason"] or "", core.SUDAH_JMS, it["note"], sync=False)
                res["sudah"] = res.get("sudah", 0) + 1
                if on_update:
                    on_update(it)
                if on_progress:
                    on_progress(k, total)
                continue
        try:
            online = env.online()
        except Exception:
            online = False
        if not online and not env.wait_online(log):
            res["stopped"] = "offline"
            break
        try:
            ok, note, _el = env.search(it["awb"], factor)
        except exc_popup as e:
            log(str(e))
            res["stopped"] = "popup"
            break
        except exc_stop as e:
            log(str(e))
            res["stopped"] = "cek"
            break
        except Exception as e:
            log("Error: %s" % (str(e).splitlines() or [type(e).__name__])[0])
            res["stopped"] = "error"
            break
        if ok:
            it["elig"] = True
            res["layak"] += 1
        else:
            kind = jmstoast.classify(note)
            if jmstoast.registered(kind):                # 084/120/122: sudah pernah diregistrasi retur: selesai, jangan didaftarkan lagi
                it["state"], it["note"] = RUN.SUDAH_JMS, jmstoast.note_for(kind, note)
                RUN.save_row(db, it)
                db.set(it["awb"], it["urut"], it["reason"] or "", core.SUDAH_JMS, it["note"])
                res["sudah"] = res.get("sudah", 0) + 1
            elif kind == jmstoast.NO_SCAN:               # belum ada scan paket bermasalah: tunggu, cek ulang berkala
                RUN.wait_add(db, it, back_state=RUN.FOTO_HILANG)
                it["state"], it["note"] = RUN.MENUNGGU, RUN.wait_note(db, it["awb"])
                RUN.save_row(db, it)
                db.set(it["awb"], it["urut"], it["reason"] or "", core.MENUNGGU_SCAN, it["note"])
                res["menunggu"] = res.get("menunggu", 0) + 1
            else:
                it["state"], it["note"] = RUN.TIDAK_BISA, (jmstoast.note_for(kind, note) if kind else note)
                RUN.save_row(db, it)
                db.set(it["awb"], it["urut"], it["reason"] or "", core.TIDAK_BISA, it["note"])
                res["tidak"] += 1
        if on_update:
            on_update(it)
        if on_progress:
            on_progress(k, total)
    return res
