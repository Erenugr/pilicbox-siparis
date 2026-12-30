#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PiliçBox masaüstü uygulaması için birim ve headless Tkinter GUI smoke testleri."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilicbox_siparis as pb  # noqa: E402


# ---------------------------------------------------------------------------
# Birim Testleri
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.100,00", 1100.0),
        ("1.100,5", 1100.5),
        ("1100,50", 1100.5),
        ("1100.50", 1100.5),
        ("1.100", 1100.0),
        ("2.500", 2500.0),
        ("1.250.000", 1250000.0),
        ("400", 400.0),
        ("400.5", 400.5),
        ("1.100,00 ₺", 1100.0),
        ("400 TL", 400.0),
        ("", 0.0),
    ],
)
def test_parse_tr_amount_valid(raw: str, expected: float) -> None:
    assert pb.parse_tr_amount(raw) == expected


@pytest.mark.parametrize("bad", ["-10", "-5,50", "abc", "12a3"])
def test_parse_tr_amount_invalid(bad: str) -> None:
    with pytest.raises(ValueError):
        pb.parse_tr_amount(bad)


def test_format_tr_amount() -> None:
    assert pb.format_tr_amount(1100.5, "₺") == "1.100,50 ₺"
    assert pb.format_tr_amount(1100.0, "TL") == "1.100,00 TL"
    assert pb.format_tr_amount(400.0, "") == "400,00"


def test_date_time_validation_and_sorting() -> None:
    assert pb.normalize_date_str("31/12/2026") == "31.12.2026"
    assert pb.normalize_date_str("2.1.2027") == "02.01.2027"
    assert pb.normalize_time_str("18:5") == "18.05"
    assert pb.normalize_time_str("9.30") == "09.30"

    with pytest.raises(ValueError):
        pb.normalize_date_str("32.12.2026")
    with pytest.raises(ValueError):
        pb.normalize_time_str("25.00")

    o1 = {"id": 1, "teslim_tarihi": "02.01.2027", "teslim_saati": "10.00", "musteri_adi": "Ahmet"}
    o2 = {"id": 2, "teslim_tarihi": "31.12.2026", "teslim_saati": "19.00", "musteri_adi": "Zeynep"}
    o3 = {"id": 3, "teslim_tarihi": "31.12.2026", "teslim_saati": "18.00", "musteri_adi": "Mehmet"}
    o4 = {"id": 4, "teslim_tarihi": "31.12.2026", "teslim_saati": "18.00", "musteri_adi": "Ali"}
    ordered = sorted([o1, o2, o3, o4], key=pb.order_sort_key)
    assert [o["id"] for o in ordered] == [4, 3, 2, 1]


def test_sqlite_crud_duplicates_products(tmp_path: Path) -> None:
    db = pb.OrderDatabase(tmp_path / "test.db", tmp_path / "yedekler")
    try:
        # Varsayılan 4 ürün tohumlanmış olmalı
        prods = db.list_products()
        assert len(prods) == 4
        assert prods[0]["ad"] == "Yılbaşı Menü" and prods[0]["fiyat"] == 1100.0
        assert prods[1]["ad"] == "Tam Tavuk Çevirme" and prods[1]["fiyat"] == 450.0
        assert prods[2]["ad"] == "Yarım Tavuk" and prods[2]["fiyat"] == 250.0
        assert prods[3]["ad"] == "İç Pilav" and prods[3]["fiyat"] == 180.0

        # Yeni ürün ekleme / silme kalıcılığı
        new_pid = db.add_product("Çeyrek Tavuk", 140.0)
        assert any(p["id"] == new_pid for p in db.list_products())
        db.delete_product(new_pid)
        assert all(p["id"] != new_pid for p in db.list_products())

        oid1 = db.add_order(
            {
                "musteri_adi": "İsmail Yılmaz",
                "telefon": "0532 111 22 33",
                "siparis_detayi": "1 x Yılbaşı Menü",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.00",
                "toplam_tutar": 1100.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Nakit",
                "alinan_miktar": 1100.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        oid2 = db.add_order(
            {
                "musteri_adi": "Ayşe Demir",
                "telefon": "",
                "siparis_detayi": "1 x Tam Tavuk Çevirme",
                "teslim_sekli": "Paket",
                "adres": "Atatürk Mah. No:12",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "19.00",
                "toplam_tutar": 400.0,
                "ucret_durumu": "Alınmadı",
                "odeme_yontemi": "",
                "alinan_miktar": 0.0,
                "not_bilgisi": "Zile basın",
                "teslim_durumu": "Bekliyor",
            }
        )

        # Türkçe büyük/küçük harf isim eşleşmesi
        assert len(db.find_duplicates("İSMAİL YILMAZ", "")) == 1
        assert len(db.find_duplicates("ismail yilmaz", "")) == 0
        # Farklı telefon biçimi eşleşmesi
        assert len(db.find_duplicates("Başka Kişi", "5321112233")) == 1
        assert len(db.find_duplicates("Başka Kişi", "+90 532 111 22 33")) == 1
        # Boş telefon diğer boş telefonla çakışmaz
        assert len(db.find_duplicates("Tamamen Yeni", "")) == 0
        # Düzenlemede kendisiyle çakışmaz
        assert len(db.find_duplicates("İsmail Yılmaz", "0532 111 22 33", exclude_id=oid1)) == 0
        assert oid2 != oid1
    finally:
        db.close()


def test_backup_rotation_keeps_last_20(tmp_path: Path) -> None:
    db = pb.OrderDatabase(tmp_path / "test.db", tmp_path / "yedekler")
    try:
        db.add_order(
            {
                "musteri_adi": "Test Müşteri",
                "telefon": "05550001122",
                "siparis_detayi": "1 x Yılbaşı Menü",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.00",
                "toplam_tutar": 1100.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Kart",
                "alinan_miktar": 1100.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        base_dt = datetime(2026, 12, 31, 10, 0)
        for i in range(25):
            path = db.create_backup(max_backups=20, now=base_dt + timedelta(minutes=i))
            assert path.exists()

        remaining = sorted((tmp_path / "yedekler").glob("pilicbox_yedek_*.db"))
        assert len(remaining) == 20
        # İlk 5 dakika silinmiş, son yedek geçerli SQLite olmalı
        assert not (tmp_path / "yedekler" / "pilicbox_yedek_31-12-2026_10-00.db").exists()
        assert (tmp_path / "yedekler" / "pilicbox_yedek_31-12-2026_10-24.db").exists()

        verify_conn = sqlite3.connect(str(remaining[-1]))
        try:
            cnt = verify_conn.execute("SELECT COUNT(*) FROM siparisler").fetchone()[0]
            assert cnt == 1
        finally:
            verify_conn.close()
    finally:
        db.close()


def test_csv_export_utf8_sig_semicolon(tmp_path: Path) -> None:
    db = pb.OrderDatabase(tmp_path / "test.db", tmp_path / "yedekler")
    try:
        db.add_order(
            {
                "musteri_adi": "Şule Çelik",
                "telefon": "0532 999 88 77",
                "siparis_detayi": "2 x Yılbaşı Menü",
                "teslim_sekli": "Paket",
                "kurye_bolgesi": "Beşevler - Kültür - Konak",
                "kurye_ucreti": 200.0,
                "adres": "Gül Sok. No:5",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.30",
                "toplam_tutar": 2400.0,
                "ucret_durumu": "Bir kısmı alındı",
                "odeme_yontemi": "IBAN",
                "alinan_miktar": 700.0,
                "not_bilgisi": "Sos ekstra",
                "teslim_durumu": "Bekliyor",
            }
        )
        csv_path = tmp_path / "export.csv"
        pb.OrderDatabase.export_csv(db.list_orders(), csv_path)

        raw = csv_path.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")

        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter=";"))
        assert len(rows) == 2
        header, row = rows
        assert "Teslim Şekli" in header
        assert "Kurye Bölgesi" in header
        assert "Kurye Ücreti (TL)" in header
        assert "Ödeme Yöntemi" in header
        assert "Kalan Tutar (TL)" in header
        assert "Şule Çelik" in row
        assert "Paket" in row
        assert "Beşevler - Kültür - Konak" in row
        assert "200,00" in row
        assert "IBAN" in row
        assert "1.700,00" in row
    finally:
        db.close()


def test_settings_atomic_save(tmp_path: Path) -> None:
    cfg_path = tmp_path / "pilicbox_ayarlar.json"
    sm = pb.SettingsManager(cfg_path)
    assert cfg_path.exists()
    sm.update({"yazici_adi": "Perkon Q800", "kagit_genisligi": "58mm", "karakter_sayisi": 32})
    loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert loaded["yazici_adi"] == "Perkon Q800"
    assert loaded["kagit_genisligi"] == "58mm"
    assert loaded["karakter_sayisi"] == 32


def test_escpos_receipt_bytes_and_width() -> None:
    order = {
        "id": 42,
        "musteri_adi": "Çağlar Şahin",
        "telefon": "0533 222 33 44",
        "teslim_sekli": "Paket",
        "adres": "Cumhuriyet Caddesi Uzun Mahalle Örnek Sokak Daire 12 İstanbul",
        "teslim_tarihi": "31.12.2026",
        "teslim_saati": "18.30",
        "siparis_detayi": "1 x Yılbaşı Menü (1.100,00 TL)\n1 x Tam Tavuk Çevirme (400,00 TL)",
        "not_bilgisi": "Acı sos bol olsun lütfen",
        "ucret_durumu": "Bir kısmı alındı",
        "odeme_yontemi": "Kart",
        "toplam_tutar": 1500.0,
        "alinan_miktar": 500.0,
        "teslim_durumu": "Bekliyor",
    }

    for width in (32, 42, 48):
        cfg = {
            **pb.DEFAULT_SETTINGS,
            "kagit_genisligi": "58mm" if width == 32 else "80mm",
            "karakter_sayisi": width,
            "besleme_satiri": 4,
            "otomatik_kesme": True,
            "kod_sayfasi": "CP857 (ESC t 13 - Standart)",
            "turkce_ascii_cevir": False,
        }
        txt = pb.ReceiptEngine.format_receipt_text(order, cfg)
        assert "₺" not in txt
        assert "1.500,00 TL" in txt
        assert "1.000,00 TL" in txt
        assert "Adres:" in txt
        assert "Mutlu Yıllar Dileriz!" in txt
        for line in txt.splitlines():
            assert len(line) <= width, f"Line exceeds {width}: {line!r}"

        raw = pb.ReceiptEngine.build_escpos_bytes(txt, cfg)
        assert raw.startswith(b"\x1b\x40\x1b\x74\x0d")
        assert b"\x0c" not in raw  # Asla Form Feed gönderilmemeli
        assert raw.endswith(b"\x0a\x0a\x0a\x0a\x1d\x56\x42\x00")
        assert "Ş".encode("cp857") in raw

    # ASCII dönüştürme modu ve otomatik kesme kapalı
    cfg_ascii = {
        **pb.DEFAULT_SETTINGS,
        "karakter_sayisi": 32,
        "besleme_satiri": 2,
        "otomatik_kesme": False,
        "turkce_ascii_cevir": True,
    }
    txt_ascii = pb.ReceiptEngine.format_receipt_text(order, cfg_ascii)
    assert "Caglar Sahin" in txt_ascii
    assert "Mutlu Yillar Dileriz!" in txt_ascii
    assert "PILICBOX" in txt_ascii
    raw_ascii = pb.ReceiptEngine.build_escpos_bytes(txt_ascii, cfg_ascii)
    assert raw_ascii.startswith(b"\x1b\x40")
    assert b"\x1b\x74" not in raw_ascii
    assert b"\x1d\x56\x42\x00" not in raw_ascii
    assert b"\x0c" not in raw_ascii
    raw_ascii.decode("ascii", errors="strict")

    # Test fişi de ₺ içermemeli ve FF üretmemeli
    test_txt = pb.ReceiptEngine.format_test_receipt_text(pb.DEFAULT_SETTINGS)
    assert "₺" not in test_txt and "1.100,00 TL" in test_txt
    assert b"\x0c" not in pb.ReceiptEngine.build_escpos_bytes(test_txt, pb.DEFAULT_SETTINGS)


# ---------------------------------------------------------------------------
# Headless Tkinter GUI Smoke Testi (xvfb-run ile çalışır)
# ---------------------------------------------------------------------------

def test_gui_smoke_end_to_end(tmp_path: Path) -> None:
    root = tk.Tk()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        root.update()

        # Başlangıçta 4 ürün kartı olmalı
        prods = app.db.list_products()
        assert len(prods) == 4
        p1_id = int(prods[0]["id"])  # Yılbaşı Menü - 1100

        # Sol tık (+1, +1) -> 2 adet, toplam 2.200,00
        app.adjust_product_qty(p1_id, 1)
        app.adjust_product_qty(p1_id, 1)
        assert app.product_counts[p1_id] == 2
        assert app.product_badge_labels[p1_id].cget("text") == "2"
        assert "2 x Yılbaşı Menü" in app.detay_text.get("1.0", "end-1c")
        assert app.toplam_var.get() == "2.200,00"

        # Sağ tık (-1) -> 1 adet, tekrar -1 -> 0, tekrar -1 -> 0 altına inmez
        app.adjust_product_qty(p1_id, -1)
        assert app.product_counts[p1_id] == 1
        assert app.toplam_var.get() == "1.100,00"
        app.adjust_product_qty(p1_id, -1)
        app.adjust_product_qty(p1_id, -1)
        assert app.product_counts.get(p1_id, 0) == 0
        assert app.product_badge_labels[p1_id].cget("text") == ""

        # Gel-Al / Paket adres görünürlüğü
        assert not app.address_frame.winfo_ismapped()
        app.teslim_sekli_var.set("Paket")
        app._sync_delivery_type_ui()
        root.update()
        assert app.address_frame.winfo_ismapped()
        app.teslim_sekli_var.set("Gel-Al")
        app._sync_delivery_type_ui()
        root.update()
        assert not app.address_frame.winfo_ismapped()

        # Ödeme durumu geçişleri ve canlı kalan hesaplama
        app.adjust_product_qty(p1_id, 1)  # 1.100,00
        app.ucret_durumu_var.set("Alınmadı")
        assert str(app.odeme_combo.cget("state")) == "disabled"
        assert str(app.alinan_entry.cget("state")) == "disabled"
        assert "1.100,00" in app.kalan_label_var.get()

        app.ucret_durumu_var.set("Bir kısmı alındı")
        assert str(app.odeme_combo.cget("state")) == "readonly"
        assert str(app.alinan_entry.cget("state")) == "normal"
        app.alinan_var.set("300,00")
        assert "800,00" in app.kalan_label_var.get()

        app.ucret_durumu_var.set("Alındı")
        assert app.alinan_var.get() == "1.100,00"
        assert "0,00" in app.kalan_label_var.get()

        # Sipariş kaydet (Alındı, Nakit)
        app.musteri_var.set("Kemal Öztürk")
        app.telefon_var.set("0532 444 55 66")
        app.odeme_yontemi_var.set("Nakit")
        app.save_order()
        root.update()

        assert app.kpi_vars["total"].get() == "1"
        assert app.kpi_vars["paid"].get() == "1"
        assert app.kpi_vars["collected"].get() == "1.100,00 ₺"
        assert app.method_vars["Nakit"].get() == "1.100,00 ₺"

        # Düzenleme modunda kendisiyle çift kayıt uyarısı vermeden güncelle
        oid = int(app.db.list_orders()[0]["id"])
        app.tree.selection_set(str(oid))
        app.edit_selected()
        assert app.editing_order_id == oid
        with mock.patch("pilicbox_siparis.messagebox.askyesno") as mock_ask:
            app.save_order()
            mock_ask.assert_not_called()

        # Yeni kayıtta aynı telefonla çift kayıt uyarısı çıkmalı
        app.musteri_var.set("Başka Ad")
        app.telefon_var.set("5324445566")
        app.detay_text.insert("1.0", "1 x Tam Tavuk Çevirme")
        app.toplam_var.set("400,00")
        with mock.patch("pilicbox_siparis.messagebox.askyesno", return_value=False) as mock_ask:
            app.save_order()
            mock_ask.assert_called_once()
        assert len(app.db.list_orders()) == 1

        # Arama filtresi
        app.search_var.set("bulunmayan")
        assert len(app.tree.get_children()) == 0
        app.clear_filters()
        assert len(app.tree.get_children()) == 1

        # ProductManagerDialog ve ReceiptPreviewDialog açılış smoke testi
        pm_dlg = pb.ProductManagerDialog(root, app.db, on_change=app.rebuild_product_cards)
        root.update()
        pm_dlg.destroy()

        order = app.db.list_orders()[0]
        rp_dlg = pb.ReceiptPreviewDialog(root, app.settings, order=order)
        root.update()
        assert "Kemal Öztürk" in rp_dlg.preview_text.get("1.0", "end-1c")
        rp_dlg.destroy()

        # Kapanış otomatik yedeği
        app._on_close()
        backups = list((tmp_path / "yedekler").glob("pilicbox_yedek_*.db"))
        assert len(backups) == 1
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_paket_fee_mousewheel_and_dpi(tmp_path: Path) -> None:
    from tkinter import font as tkfont, ttk

    root = tk.Tk()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        root.geometry("1024x550+0+0")
        root.update()

        # DPI ölçeği, Treeview rowheight ve form başlangıç konumu
        assert app.scale >= 1.0
        style = ttk.Style(root)
        row_h = int(style.lookup("Treeview", "rowheight"))
        body_font = tkfont.Font(root=root, family="Segoe UI", size=9)
        assert row_h >= body_font.metrics("linespace") + 8
        assert app.form_canvas.yview()[0] == 0.0

        prods = app.db.list_products()
        p1_id = int(prods[0]["id"])  # Yılbaşı Menü - 1100
        p2_id = int(prods[1]["id"])  # Tam Tavuk Çevirme - 450
        p3_id = int(prods[2]["id"])  # Yarım Tavuk - 250
        p4_id = int(prods[3]["id"])  # İç Pilav - 180

        opts = pb.courier_zone_options()
        assert len(opts) == 6
        opt_besevler = opts[0]   # 200 TL
        opt_gumustepe = opts[1]  # 250 TL
        opt_ihsaniye = opts[2]   # 200 TL
        opt_ozluce = opts[3]     # 300 TL
        opt_yunuseli = opts[4]   # 300 TL
        opt_manuel = opts[5]     # 0 TL

        # 1) Ürün seç -> Paket (varsayılan Beşevler +200) -> bölge değiştir (Gümüştepe +250, Özlüce +300) -> yeni ürün -> Gel-Al (-300)
        app.adjust_product_qty(p1_id, 1)
        assert app.toplam_var.get() == "1.100,00"
        app.teslim_sekli_var.set("Paket")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "1.300,00"
        app.kurye_bolgesi_var.set(opt_gumustepe)
        assert app.toplam_var.get() == "1.350,00"
        app.kurye_bolgesi_var.set(opt_ihsaniye)
        assert app.toplam_var.get() == "1.300,00"
        app.kurye_bolgesi_var.set(opt_ozluce)
        assert app.toplam_var.get() == "1.400,00"
        app.kurye_bolgesi_var.set(opt_yunuseli)
        assert app.toplam_var.get() == "1.400,00"
        app.adjust_product_qty(p2_id, 1)  # +450
        app.adjust_product_qty(p3_id, 1)  # +250
        app.adjust_product_qty(p4_id, 1)  # +180
        assert app.toplam_var.get() == "2.280,00"
        app.teslim_sekli_var.set("Gel-Al")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "1.980,00"

        # 2) Boş formda önce Paket -> 200 -> ürün ekle -> 1.300 -> ürün sil -> 200 -> Manuel (0) -> 0 -> Gel-Al -> 0
        app.clear_form()
        app.teslim_sekli_var.set("Paket")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "200,00"
        app.adjust_product_qty(p1_id, 1)
        assert app.toplam_var.get() == "1.300,00"
        app.adjust_product_qty(p1_id, -1)
        assert app.toplam_var.get() == "200,00"
        app.kurye_bolgesi_var.set(opt_manuel)
        assert app.toplam_var.get() == "0,00"
        app.teslim_sekli_var.set("Gel-Al")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "0,00"

        # 3) Elle tutar -> Paket (Beşevler 200) -> Gümüştepe (250) -> Özlüce (300) -> Manuel (0) -> Gel-Al
        app.clear_form()
        app.toplam_var.set("750,00")
        app.teslim_sekli_var.set("Paket")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "950,00"
        app.kurye_bolgesi_var.set(opt_gumustepe)
        assert app.toplam_var.get() == "1.000,00"
        app.kurye_bolgesi_var.set(opt_ozluce)
        assert app.toplam_var.get() == "1.050,00"
        app.kurye_bolgesi_var.set(opt_manuel)
        assert app.toplam_var.get() == "750,00"
        app.teslim_sekli_var.set("Gel-Al")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "750,00"

        # 4) Alındı ve Bir kısmı alındı senkronizasyonu
        app.clear_form()
        app.ucret_durumu_var.set("Alındı")
        app.toplam_var.set("1.100,00")
        app.teslim_sekli_var.set("Paket")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "1.300,00"
        assert app.alinan_var.get() == "1.300,00"

        app.clear_form()
        app.adjust_product_qty(p1_id, 1)
        app.ucret_durumu_var.set("Bir kısmı alındı")
        app.alinan_var.set("300,00")
        assert "800,00" in app.kalan_label_var.get()
        app.teslim_sekli_var.set("Paket")
        app.kurye_bolgesi_var.set(opt_ozluce)
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "1.400,00"
        assert "1.100,00" in app.kalan_label_var.get()

        # 5) Kayıtlı 300 TL Özlüce Paket siparişi düzenlemede çift ücret eklemez; Gel-Al yapılınca -300 TL düşer
        app.musteri_var.set("Paket Test")
        app.save_order()
        saved = app.db.list_orders()[0]
        assert saved["toplam_tutar"] == 1400.0
        assert saved["kurye_bolgesi"] == "Özlüce - Altınşehir - 23 Nisan"
        assert saved["kurye_ucreti"] == 300.0
        app.load_order_into_form(saved)
        assert app.toplam_var.get() == "1.400,00"
        assert app.kurye_bolgesi_var.get() == opt_ozluce
        assert app._applied_paket_fee == 300.0
        assert app._paket_fee_applied is True
        app.teslim_sekli_var.set("Gel-Al")
        app._on_delivery_type_changed()
        assert app.toplam_var.get() == "1.100,00"

        # 5b) Eski sürümden bölgelemesiz kayıtlı Paket siparişi düzenlemede toplam tutarı bozmaz
        legacy_id = app.db.add_order(
            {
                "musteri_adi": "Eski Paket",
                "siparis_detayi": "1 x Yılbaşı Menü (1.100,00 TL)",
                "teslim_sekli": "Paket",
                "adres": "Eski Mah.",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "20.00",
                "toplam_tutar": 1200.0,
                "ucret_durumu": "Alınmadı",
                "odeme_yontemi": "",
                "alinan_miktar": 0.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        legacy = app.db.get_order(legacy_id)
        assert legacy is not None
        app.load_order_into_form(legacy)
        assert app.kurye_bolgesi_var.get() == pb.CUSTOM_COURIER_ZONE_OPTION
        assert app._applied_paket_fee == 0.0
        assert app.toplam_var.get() == "1.200,00"

        # 6) Fare tekerleği form içindeki alt widget'tan form_canvas'ı kaydırmalı
        app.clear_form()
        app.teslim_sekli_var.set("Paket")
        app._on_delivery_type_changed()
        root.update()

        class _Evt:
            pass

        evt = _Evt()
        evt.x_root = 0
        evt.y_root = 0
        evt.widget = app.musteri_entry
        evt.num = 5
        evt.delta = -120
        evt.state = 0

        with (
            mock.patch.object(app.root, "winfo_containing", return_value=app.musteri_entry),
            mock.patch.object(app.form_canvas, "yview_scroll") as mock_scroll,
        ):
            ret = app._on_global_mousewheel(evt)  # type: ignore[arg-type]
            if app.form_canvas.yview() != (0.0, 1.0):
                assert ret == "break"
                mock_scroll.assert_called_once_with(2, "units")

        app._on_close()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_urgency_classification() -> None:
    now = datetime(2026, 12, 31, 17, 45)
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "31.12.2026", "teslim_saati": "17.44", "teslim_durumu": "Bekliyor"},
        now=now,
    ) == "overdue"
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "31.12.2026", "teslim_saati": "17.45", "teslim_durumu": "Bekliyor"},
        now=now,
    ) == "upcoming"
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "31.12.2026", "teslim_saati": "18.15", "teslim_durumu": "Bekliyor"},
        now=now,
    ) == "upcoming"
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "31.12.2026", "teslim_saati": "18.16", "teslim_durumu": "Bekliyor"},
        now=now,
    ) == "normal"
    # Teslim edilmiş gecikmeli sipariş uyarı vermez
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "31.12.2026", "teslim_saati": "16.00", "teslim_durumu": "Teslim Edildi"},
        now=now,
    ) == "normal"
    # Geçersiz tarih/saat normal döner
    assert pb.parse_order_datetime({"teslim_tarihi": "99.99.2026", "teslim_saati": "18.00"}) is None
    assert pb.classify_order_urgency(
        {"teslim_tarihi": "bozuk", "teslim_saati": "18.00", "teslim_durumu": "Bekliyor"},
        now=now,
    ) == "normal"


def test_hourly_production_plan_and_kitchen_receipt() -> None:
    products = [
        {"id": 1, "ad": "Yılbaşı Menü", "fiyat": 1100.0},
        {"id": 2, "ad": "Tam Tavuk Çevirme", "fiyat": 400.0},
    ]
    orders = [
        {
            "id": 1,
            "musteri_adi": "Ali",
            "siparis_detayi": "2 x Yılbaşı Menü (2.200,00 TL)",
            "teslim_sekli": "Gel-Al",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.10",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 2,
            "musteri_adi": "Veli",
            "siparis_detayi": "1 x yılbaşı menü\n1 x Tam Tavuk Çevirme (400,00 TL)\nSos ekstra",
            "teslim_sekli": "Paket",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.45",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 3,
            "musteri_adi": "Teslim Edilmiş",
            "siparis_detayi": "5 x Yılbaşı Menü",
            "teslim_sekli": "Gel-Al",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.00",
            "teslim_durumu": "Teslim Edildi",
        },
        {
            "id": 4,
            "musteri_adi": "Ertesi Gün",
            "siparis_detayi": "2 x Tam Tavuk Çevirme",
            "teslim_sekli": "Gel-Al",
            "teslim_tarihi": "01.01.2027",
            "teslim_saati": "13.00",
            "teslim_durumu": "Bekliyor",
        },
    ]

    # 60 dakikalık slot (sadece bekleyen, 31.12.2026)
    plan60 = pb.build_hourly_production_plan(
        orders, target_date="31.12.2026", only_pending=True, products_cache=products, slot_minutes=60
    )
    assert plan60["total_orders"] == 2
    assert plan60["total_gel_al"] == 1
    assert plan60["total_paket"] == 1
    assert plan60["totals"] == [("Yılbaşı Menü", 3), ("Tam Tavuk Çevirme", 1)]
    assert len(plan60["slots"]) == 1
    slot0 = plan60["slots"][0]
    assert slot0["slot_label"] == "18.00 - 18.59"
    assert slot0["custom_lines"] == ["#0002: Sos ekstra"]

    # 30 dakikalık slot -> 18.00-18.29 ve 18.30-18.59 olmak üzere 2 dilim
    plan30 = pb.build_hourly_production_plan(
        orders, target_date="31.12.2026", only_pending=True, products_cache=products, slot_minutes=30
    )
    assert [s["slot_label"] for s in plan30["slots"]] == ["18.00 - 18.29", "18.30 - 18.59"]

    # Tam saat -> 18.10 ve 18.45
    plan0 = pb.build_hourly_production_plan(
        orders, target_date="31.12.2026", only_pending=True, products_cache=products, slot_minutes=0
    )
    assert [s["slot_label"] for s in plan0["slots"]] == ["18.10", "18.45"]

    # only_pending=False -> teslim edilmiş #3 de dahil
    plan_all = pb.build_hourly_production_plan(
        orders, target_date="31.12.2026", only_pending=False, products_cache=products, slot_minutes=60
    )
    assert plan_all["total_orders"] == 3
    assert plan_all["totals"] == [("Yılbaşı Menü", 8), ("Tam Tavuk Çevirme", 1)]

    # 32 / 42 / 48 karakter genişliklerinde ₺ yok, FF yok, satır sınırı korunur
    for width in (32, 42, 48):
        cfg = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": width}
        txt = pb.ReceiptEngine.format_kitchen_plan_receipt_text(plan60, cfg)
        assert "₺" not in txt
        assert "MUTFAK PLANI" in txt
        assert "3 adet" in txt
        for line in txt.splitlines():
            assert len(line) <= width, f"Kitchen line exceeds {width}: {line!r}"
        raw = pb.ReceiptEngine.build_escpos_bytes(txt, cfg)
        assert b"\x0c" not in raw

    # ASCII modu katı ASCII olmalı
    cfg_ascii = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": 32, "turkce_ascii_cevir": True}
    txt_ascii = pb.ReceiptEngine.format_kitchen_plan_receipt_text(plan60, cfg_ascii)
    txt_ascii.encode("ascii", errors="strict")


def test_courier_orders_and_dispatch_receipt() -> None:
    orders = [
        {
            "id": 10,
            "musteri_adi": "Gel-Al Müşteri",
            "telefon": "0532 000 00 00",
            "teslim_sekli": "Gel-Al",
            "adres": "",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "17.00",
            "siparis_detayi": "1 x Yılbaşı Menü",
            "toplam_tutar": 1100.0,
            "ucret_durumu": "Alınmadı",
            "odeme_yontemi": "",
            "alinan_miktar": 0.0,
            "not_bilgisi": "",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 11,
            "musteri_adi": "Zeynep Kurye",
            "telefon": "0533 111 22 33",
            "teslim_sekli": "Paket",
            "adres": "Cumhuriyet Caddesi Çok Uzun Bir Mahalle İsmi Sokak No:99 Daire:12",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "19.00",
            "siparis_detayi": "1 x Yılbaşı Menü (1.100,00 TL)",
            "toplam_tutar": 1200.0,
            "ucret_durumu": "Bir kısmı alındı",
            "odeme_yontemi": "IBAN",
            "alinan_miktar": 500.0,
            "not_bilgisi": "Zile 2 kez basın",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 12,
            "musteri_adi": "Ali Ödendi",
            "telefon": "0555 222 33 44",
            "teslim_sekli": "Paket",
            "adres": "",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.00",
            "siparis_detayi": "1 x Tam Tavuk Çevirme",
            "toplam_tutar": 500.0,
            "ucret_durumu": "Alındı",
            "odeme_yontemi": "Kart",
            "alinan_miktar": 500.0,
            "not_bilgisi": "",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 13,
            "musteri_adi": "Teslim Edilmiş Paket",
            "telefon": "0505 333 44 55",
            "teslim_sekli": "Paket",
            "adres": "Eski Adres",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "17.30",
            "siparis_detayi": "1 x Tam Tavuk Çevirme",
            "toplam_tutar": 500.0,
            "ucret_durumu": "Alınmadı",
            "odeme_yontemi": "",
            "alinan_miktar": 0.0,
            "not_bilgisi": "",
            "teslim_durumu": "Teslim Edildi",
        },
    ]

    courier = pb.get_courier_orders(orders, target_date="31.12.2026", only_pending=True)
    # Saat sırasına göre #12 (18.00), #11 (19.00); Gel-Al (#10) ve Teslim Edildi (#13) hariç
    assert [o["id"] for o in courier] == [12, 11]

    for width in (32, 42, 48):
        cfg = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": width}
        txt = pb.ReceiptEngine.format_courier_dispatch_receipt_text(
            courier, cfg, target_date="31.12.2026"
        )
        assert "₺" not in txt
        assert "KURYE" in txt
        assert "(Adres girilmemiş)" in txt
        assert "700,00 TL" in txt
        assert "ÖDENDİ (Kart)" in txt
        for line in txt.splitlines():
            assert len(line) <= width, f"Courier line exceeds {width}: {line!r}"
        assert b"\x0c" not in pb.ReceiptEngine.build_escpos_bytes(txt, cfg)

    cfg_ascii = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": 32, "turkce_ascii_cevir": True}
    txt_ascii = pb.ReceiptEngine.format_courier_dispatch_receipt_text(
        courier, cfg_ascii, target_date="31.12.2026"
    )
    txt_ascii.encode("ascii", errors="strict")


def test_kitchen_courier_dialogs_and_urgency_ui(tmp_path: Path) -> None:
    root = tk.Tk()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        app._now_provider = lambda: datetime(2026, 12, 31, 17, 45)

        oid_overdue = app.db.add_order(
            {
                "musteri_adi": "Geciken Müşteri",
                "telefon": "0532 111 11 11",
                "siparis_detayi": "1 x Tam Tavuk Çevirme (400,00 TL)",
                "teslim_sekli": "Paket",
                "adres": "Gül Sok. No:1",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "17.15",
                "toplam_tutar": 500.0,
                "ucret_durumu": "Alınmadı",
                "odeme_yontemi": "",
                "alinan_miktar": 0.0,
                "not_bilgisi": "Acil",
                "teslim_durumu": "Bekliyor",
            }
        )
        oid_upcoming = app.db.add_order(
            {
                "musteri_adi": "Yaklaşan Müşteri",
                "telefon": "0533 222 22 22",
                "siparis_detayi": "2 x Yılbaşı Menü (2.200,00 TL)",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.00",
                "toplam_tutar": 2200.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Kart",
                "alinan_miktar": 2200.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        app.refresh_orders()
        root.update()

        assert "Geciken: 1" in app.overdue_pill_btn._text
        assert "Yaklaşan: 1" in app.upcoming_pill_btn._text
        assert app.next_delivery_var.get() == "Sıradaki: 18.00"
        assert "overdue" in app.tree.item(str(oid_overdue), "tags")
        assert "upcoming" in app.tree.item(str(oid_upcoming), "tags")
        assert app.tree.item(str(oid_overdue), "values")[12] == "! Gecikti"
        assert app.tree.item(str(oid_upcoming), "values")[12] == "● Yaklaşıyor"

        # Aciliyet filtresi tıklama geçişi
        app.toggle_urgency_filter("Geciken")
        assert len(app.tree.get_children()) == 1
        assert app.tree.get_children()[0] == str(oid_overdue)
        app.toggle_urgency_filter("Geciken")
        assert len(app.tree.get_children()) == 2

        app.toggle_urgency_filter("Yaklaşan")
        assert len(app.tree.get_children()) == 1
        assert app.tree.get_children()[0] == str(oid_upcoming)
        app.clear_filters()
        assert len(app.tree.get_children()) == 2

        # KitchenPlanDialog smoke testi
        kp = pb.KitchenPlanDialog(root, app.db, app.settings, initial_date="31.12.2026")
        root.update()
        assert kp.plan["total_orders"] == 2
        assert "Yılbaşı Menü" in kp.preview_text.get("1.0", "end-1c")
        kp.slot_var.set("30")
        root.update()
        assert len(kp.plan["slots"]) == 2
        kp.destroy()

        # CourierDispatchDialog smoke testi + borç uyarılı teslim etme
        changed = []
        cd = pb.CourierDispatchDialog(
            root,
            app.db,
            app.settings,
            on_change=lambda: changed.append(True),
            initial_date="31.12.2026",
        )
        root.update()
        assert [o["id"] for o in cd.courier_orders] == [oid_overdue]
        assert "Geciken Müşteri" in cd.preview_text.get("1.0", "end-1c")
        cd.tree.selection_set(str(oid_overdue))
        with mock.patch("pilicbox_siparis.messagebox.askyesno", return_value=True) as mock_ask:
            cd.mark_selected_delivered()
            mock_ask.assert_called_once()
        assert changed == [True]
        assert cd.courier_orders == []
        cd.destroy()

        app._on_close()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_db_migration_existing_products_and_zones(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    with conn:
        conn.execute(
            """
            CREATE TABLE siparisler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                musteri_adi TEXT NOT NULL,
                telefon TEXT DEFAULT '',
                siparis_detayi TEXT NOT NULL,
                teslim_sekli TEXT NOT NULL DEFAULT 'Gel-Al',
                adres TEXT DEFAULT '',
                teslim_tarihi TEXT NOT NULL,
                teslim_saati TEXT NOT NULL,
                toplam_tutar REAL NOT NULL DEFAULT 0,
                ucret_durumu TEXT NOT NULL DEFAULT 'Alınmadı',
                odeme_yontemi TEXT DEFAULT '',
                alinan_miktar REAL NOT NULL DEFAULT 0,
                not_bilgisi TEXT DEFAULT '',
                teslim_durumu TEXT NOT NULL DEFAULT 'Bekliyor',
                olusturma_zamani TEXT NOT NULL,
                guncelleme_zamani TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE urunler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ad TEXT NOT NULL UNIQUE,
                fiyat REAL NOT NULL DEFAULT 0,
                sira INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        conn.execute(
            "INSERT INTO urunler (ad, fiyat, sira) VALUES ('Yılbaşı Menü', 1100.0, 1)"
        )
        conn.execute(
            "INSERT INTO urunler (ad, fiyat, sira) VALUES ('Tam Tavuk Çevirme', 400.0, 2)"
        )
        conn.execute("INSERT INTO meta (key, value) VALUES ('seeded_default_products', '1')")
        conn.execute(
            """
            INSERT INTO siparisler (
                musteri_adi, telefon, siparis_detayi, teslim_sekli, adres,
                teslim_tarihi, teslim_saati, toplam_tutar, ucret_durumu,
                odeme_yontemi, alinan_miktar, not_bilgisi, teslim_durumu,
                olusturma_zamani, guncelleme_zamani
            ) VALUES (
                'Eski Müşteri', '0532 100 20 30', '1 x Tam Tavuk Çevirme', 'Paket', 'Konak Mah.',
                '31.12.2026', '18.00', 500.0, 'Alınmadı', '', 0.0, '', 'Bekliyor',
                '24.12.2026 12:00:00', '24.12.2026 12:00:00'
            )
            """
        )
    conn.close()

    # 1) İlk açılışta şema sütunları ve 2026-12 ürün güncellemesi uygulanmalı
    db = pb.OrderDatabase(db_path, tmp_path / "yedekler")
    try:
        cols = {str(r["name"]) for r in db.conn.execute("PRAGMA table_info(siparisler)").fetchall()}
        assert "kurye_bolgesi" in cols
        assert "kurye_ucreti" in cols

        prods = {str(p["ad"]): float(p["fiyat"]) for p in db.list_products()}
        assert prods["Yılbaşı Menü"] == 1100.0
        assert prods["Tam Tavuk Çevirme"] == 450.0
        assert prods["Yarım Tavuk"] == 250.0
        assert prods["İç Pilav"] == 180.0

        orders = db.list_orders()
        assert len(orders) == 1
        assert orders[0]["musteri_adi"] == "Eski Müşteri"
        assert orders[0]["toplam_tutar"] == 500.0
        assert orders[0]["kurye_bolgesi"] == ""
        assert orders[0]["kurye_ucreti"] == 0.0

        # Kullanıcı fiyatı elle değiştirsin; sonraki açılışta ezilmemeli
        pilav_id = next(int(p["id"]) for p in db.list_products() if p["ad"] == "İç Pilav")
        db.update_product(pilav_id, "İç Pilav", 195.0)
    finally:
        db.close()

    db2 = pb.OrderDatabase(db_path, tmp_path / "yedekler")
    try:
        prods2 = {str(p["ad"]): float(p["fiyat"]) for p in db2.list_products()}
        assert prods2["İç Pilav"] == 195.0
    finally:
        db2.close()

    # 2) Bölge ve kurye ücreti fiş satırları 32 / 42 / 48 karakter genişliğini aşmamalı
    zone_order = {
        "id": 99,
        "musteri_adi": "Bursa Test",
        "telefon": "0533 000 11 22",
        "teslim_sekli": "Paket",
        "kurye_bolgesi": "Yunuseli - Güneştepe - Akpınar - Korupark",
        "kurye_ucreti": 300.0,
        "adres": "Akpınar Mah. 10. Sok. No:5",
        "teslim_tarihi": "31.12.2026",
        "teslim_saati": "19.00",
        "siparis_detayi": "1 x Tam Tavuk Çevirme (450,00 TL)\n1 x İç Pilav (180,00 TL)",
        "toplam_tutar": 930.0,
        "ucret_durumu": "Alınmadı",
        "odeme_yontemi": "",
        "alinan_miktar": 0.0,
        "not_bilgisi": "",
        "teslim_durumu": "Bekliyor",
    }
    for width in (32, 42, 48):
        cfg = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": width}
        r_txt = pb.ReceiptEngine.format_receipt_text(zone_order, cfg)
        assert "Bölge:" in r_txt and "300,00 TL" in r_txt and "₺" not in r_txt
        for line in r_txt.splitlines():
            assert len(line) <= width, f"Receipt line exceeds {width}: {line!r}"
        c_txt = pb.ReceiptEngine.format_courier_dispatch_receipt_text([zone_order], cfg, "31.12.2026")
        assert "Bölge:" in c_txt and "₺" not in c_txt
        for line in c_txt.splitlines():
            assert len(line) <= width, f"Courier line exceeds {width}: {line!r}"


# ---------------------------------------------------------------------------
# v2.3.0 MutfakPOS Uyumlu Yazdırma, Tanılama, TCP/9100 ve GDI Kısa Fiş Testleri
# ---------------------------------------------------------------------------

def test_escpos_cut_commands_and_trailing_reset() -> None:
    sample_text = "PİLİÇBOX\nTest Satırı\n100,00 TL"
    for label, cmd_bytes in pb.ESC_POS_CUT_COMMANDS.items():
        cfg = {
            **pb.DEFAULT_SETTINGS,
            "otomatik_kesme": True,
            "kesme_komutu": label,
            "son_reset_gonder": False,
            "besleme_satiri": 2,
        }
        raw = pb.ReceiptEngine.build_escpos_bytes(sample_text, cfg)
        assert b"\x0c" not in raw
        assert raw.endswith(b"\x0a\x0a" + cmd_bytes)

        cfg_reset = {**cfg, "son_reset_gonder": True}
        raw_reset = pb.ReceiptEngine.build_escpos_bytes(sample_text, cfg_reset)
        assert b"\x0c" not in raw_reset
        assert raw_reset.endswith(b"\x0a\x0a" + cmd_bytes + b"\x1b\x40")

    cfg_nocut_reset = {
        **pb.DEFAULT_SETTINGS,
        "otomatik_kesme": False,
        "son_reset_gonder": True,
        "besleme_satiri": 3,
    }
    raw_nocut_reset = pb.ReceiptEngine.build_escpos_bytes(sample_text, cfg_nocut_reset)
    for cmd_bytes in pb.ESC_POS_CUT_COMMANDS.values():
        assert cmd_bytes not in raw_nocut_reset
    assert raw_nocut_reset.endswith(b"\x0a\x0a\x0a\x1b\x40")


def test_raw_escpos_abort_printer_and_preflight_status(monkeypatch) -> None:
    import types

    class FakeWin32Print:
        def __init__(self, status=0, attrs=0, write_exc=None, write_return=None):
            self.calls: list[str] = []
            self.status = status
            self.attrs = attrs
            self.write_exc = write_exc
            self.write_return = write_return

        def OpenPrinter(self, name):
            self.calls.append(f"OpenPrinter:{name}")
            return 101

        def GetPrinter(self, handle, level):
            self.calls.append(f"GetPrinter:{handle}:{level}")
            return {
                "pPrinterName": "Perkon Q800",
                "pPortName": "USB001",
                "Status": self.status,
                "Attributes": self.attrs,
                "cJobs": 0,
            }

        def StartDocPrinter(self, handle, level, docinfo):
            self.calls.append(f"StartDocPrinter:{docinfo[2]}")

        def StartPagePrinter(self, handle):
            self.calls.append("StartPagePrinter")

        def WritePrinter(self, handle, data):
            self.calls.append(f"WritePrinter:{len(data)}")
            if self.write_exc is not None:
                raise self.write_exc
            if self.write_return is not None:
                return self.write_return
            return len(data)

        def AbortPrinter(self, handle):
            self.calls.append("AbortPrinter")

        def EndPagePrinter(self, handle):
            self.calls.append("EndPagePrinter")

        def EndDocPrinter(self, handle):
            self.calls.append("EndDocPrinter")

        def ClosePrinter(self, handle):
            self.calls.append("ClosePrinter")

    fake_sys = types.SimpleNamespace(platform="win32")
    monkeypatch.setattr(pb, "sys", fake_sys)

    # 1) Normal akış: AbortPrinter çağrılmamalı
    wp_ok = FakeWin32Print()
    monkeypatch.setattr(pb, "win32print", wp_ok)
    pb.ReceiptEngine.print_raw_escpos("Perkon Q800", b"ABCDE", "Job1")
    assert wp_ok.calls == [
        "OpenPrinter:Perkon Q800",
        "GetPrinter:101:2",
        "StartDocPrinter:RAW",
        "StartPagePrinter",
        "WritePrinter:5",
        "EndPagePrinter",
        "EndDocPrinter",
        "ClosePrinter",
    ]

    # 2) WritePrinter hatası: AbortPrinter ve ClosePrinter çağrılmalı; EndPage/EndDoc olmamalı
    wp_err = FakeWin32Print(write_exc=OSError("USB koptu"))
    monkeypatch.setattr(pb, "win32print", wp_err)
    with pytest.raises(OSError, match="USB koptu"):
        pb.ReceiptEngine.print_raw_escpos("Perkon Q800", b"ABCDE", "Job2")
    assert "AbortPrinter" in wp_err.calls
    assert "ClosePrinter" in wp_err.calls
    assert "EndPagePrinter" not in wp_err.calls
    assert "EndDocPrinter" not in wp_err.calls

    # 3) Eksik bayt yazma: RuntimeError ve AbortPrinter
    wp_partial = FakeWin32Print(write_return=2)
    monkeypatch.setattr(pb, "win32print", wp_partial)
    with pytest.raises(RuntimeError, match="eksik veri"):
        pb.ReceiptEngine.print_raw_escpos("Perkon Q800", b"ABCDE", "Job3")
    assert "AbortPrinter" in wp_partial.calls
    assert "EndDocPrinter" not in wp_partial.calls

    # 4) Çevrimdışı/Duraklatılmış/Kağıt bitti ön kontrolü: StartDocPrinter çağrılmadan durmalı
    wp_off = FakeWin32Print(
        status=pb.WIN_PRINTER_STATUS_PAUSED | pb.WIN_PRINTER_STATUS_PAPER_OUT
    )
    monkeypatch.setattr(pb, "win32print", wp_off)
    with pytest.raises(RuntimeError, match="Duraklatılmış"):
        pb.ReceiptEngine.print_raw_escpos("Perkon Q800", b"ABCDE", "Job4")
    assert "StartDocPrinter:RAW" not in wp_off.calls
    assert "ClosePrinter" in wp_off.calls


def test_printer_diagnostics_analysis() -> None:
    # USB + BIDI + takılı iş → GDI önerilir
    d_usb = pb.ReceiptEngine.analyze_printer_info(
        {
            "pPrinterName": "Perkon Q800",
            "pPortName": "USB001",
            "pDriverName": "POS-80",
            "pPrintProcessor": "winprint",
            "pDatatype": "RAW",
            "Status": 0,
            "Attributes": pb.WIN_PRINTER_ATTR_ENABLE_BIDI,
            "cJobs": 2,
        },
        current_mode=pb.PRINT_MODE_RAW,
    )
    assert d_usb["port_type"] == "USB"
    assert d_usb["bidi_enabled"] is True
    assert d_usb["jobs"] == 2
    assert d_usb["recommended_mode"] == pb.PRINT_MODE_GDI
    assert any("İki yönlü" in w for w in d_usb["warnings"])
    assert any("2 adet" in w for w in d_usb["warnings"])

    # IP portu → TCP 9100 önerilir
    d_ip = pb.ReceiptEngine.analyze_printer_info(
        {
            "pPrinterName": "Perkon LAN",
            "pPortName": "IP_192.168.1.200",
            "Status": 0,
            "Attributes": 0,
            "cJobs": 0,
        },
        current_mode=pb.PRINT_MODE_RAW,
    )
    assert d_ip["port_type"] == "IP"
    assert d_ip["detected_ip"] == "192.168.1.200"
    assert d_ip["recommended_mode"] == pb.PRINT_MODE_TCP

    # COM portu → COM çakışma uyarısı
    d_com = pb.ReceiptEngine.analyze_printer_info(
        {
            "pPrinterName": "Perkon Seri",
            "pPortName": "COM3:",
            "Status": 0,
            "Attributes": pb.WIN_PRINTER_ATTR_DIRECT,
            "cJobs": 0,
        },
        current_mode=pb.PRINT_MODE_RAW,
    )
    assert d_com["port_type"] == "COM"
    assert d_com["direct_print"] is True
    assert any("COM" in w for w in d_com["warnings"])
    assert any("Doğrudan" in w for w in d_com["warnings"])

    # Sağlıklı USB yazıcı zaten GDI modunda → uyarı yok, öneri yok
    d_clean = pb.ReceiptEngine.analyze_printer_info(
        {
            "pPrinterName": "Perkon Q800",
            "pPortName": "USB001",
            "Status": 0,
            "Attributes": 0,
            "cJobs": 0,
        },
        current_mode=pb.PRINT_MODE_GDI,
    )
    assert d_clean["warnings"] == []
    assert d_clean["recommended_mode"] is None


def test_network_tcp_escpos_and_print_receipt_dispatcher() -> None:
    import socket
    import threading

    received = bytearray()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()

    def _serve() -> None:
        conn, _ = server.accept()
        with conn:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                received.extend(chunk)

    th = threading.Thread(target=_serve, daemon=True)
    th.start()
    try:
        cfg = {
            **pb.DEFAULT_SETTINGS,
            "yazdirma_modu": pb.PRINT_MODE_TCP,
            "yazici_ip": host,
            "yazici_port": port,
            "son_reset_gonder": True,
        }
        receipt_txt = "PİLİÇBOX\nTCP Test\n180,00 TL"
        expected = pb.ReceiptEngine.build_escpos_bytes(receipt_txt, cfg)
        pb.ReceiptEngine.print_receipt(receipt_txt, cfg, "TCP Job")
        th.join(timeout=3.0)
        assert bytes(received) == expected
    finally:
        server.close()

    with pytest.raises(RuntimeError, match="IP"):
        pb.ReceiptEngine.print_network_escpos("", 9100, b"TEST")
    with pytest.raises(RuntimeError, match="port"):
        pb.ReceiptEngine.print_network_escpos("127.0.0.1", 70000, b"TEST")


def test_gdi_short_receipt_dimensions_and_mocked_gdi(monkeypatch) -> None:
    import types

    w58, l58_short = pb.ReceiptEngine.compute_gdi_receipt_dimensions(["a"] * 10, "58mm")
    w80, l80_long = pb.ReceiptEngine.compute_gdi_receipt_dimensions(["a"] * 45, "80mm")
    assert w58 == 580 and w80 == 800
    assert 450 <= l58_short < l80_long <= 6000

    class FakeLogFont:
        pass

    class FakeWin32Print:
        def __init__(self):
            self.calls: list[str] = []

        def OpenPrinter(self, name):
            self.calls.append(f"OpenPrinter:{name}")
            return 77

        def GetPrinter(self, handle, level):
            return {"pPrinterName": "Perkon", "pPortName": "USB001", "Status": 0, "Attributes": 0, "pDevMode": None}

        def DocumentProperties(self, *args):
            return 120

        def ClosePrinter(self, handle):
            self.calls.append("ClosePrinter")

        def GetDeviceCaps(self, hdc, idx):
            if idx == 88:
                return 203
            if idx == 90:
                return 203
            if idx == 8:
                return 576
            return 0

        def StartDoc(self, hdc, docinfo):
            self.calls.append(f"StartDoc:{docinfo[0]}")

        def StartPage(self, hdc):
            self.calls.append("StartPage")

        def AbortDoc(self, hdc):
            self.calls.append("AbortDoc")

        def EndPage(self, hdc):
            self.calls.append("EndPage")

        def EndDoc(self, hdc):
            self.calls.append("EndDoc")

    class FakeWin32Gui:
        def __init__(self, fail_draw=False):
            self.calls: list[str] = []
            self.draw_flags: list[int] = []
            self.fail_draw = fail_draw
            self._next = 10

        def LOGFONT(self):
            return FakeLogFont()

        def CreateDC(self, driver, device, dm):
            self.calls.append(f"CreateDC:{driver}:{device}")
            return 555

        def CreateFontIndirect(self, lf):
            self._next += 1
            return self._next

        def SelectObject(self, hdc, obj):
            return 1

        def GetTextExtentPoint32(self, hdc, text):
            return (len(text) * 10, 24)

        def SetBkMode(self, hdc, mode):
            self.calls.append(f"SetBkMode:{mode}")

        def SetTextColor(self, hdc, color):
            self.calls.append(f"SetTextColor:{color}")

        def DrawText(self, hdc, text, count, rect, flags):
            self.draw_flags.append(flags)
            if self.fail_draw:
                raise RuntimeError("GDI draw failed")
            self.calls.append(f"DrawText:{text}")

        def DeleteObject(self, obj):
            self.calls.append(f"DeleteObject:{obj}")

        def DeleteDC(self, hdc):
            self.calls.append("DeleteDC")

    fake_sys = types.SimpleNamespace(platform="win32")
    monkeypatch.setattr(pb, "sys", fake_sys)
    monkeypatch.setattr(pb, "pywintypes", None)
    monkeypatch.setattr(pb, "win32con", None)

    wp_ok = FakeWin32Print()
    wg_ok = FakeWin32Gui()
    monkeypatch.setattr(pb, "win32print", wp_ok)
    monkeypatch.setattr(pb, "win32gui", wg_ok)
    pb.ReceiptEngine.print_gdi_short_receipt(
        "Perkon Q800", "PİLİÇBOX\nA & B\n180,00 TL", pb.DEFAULT_SETTINGS, "GDI Job"
    )
    assert "CreateDC:WINSPOOL:Perkon Q800" in wg_ok.calls
    assert "StartDoc:GDI Job" in wp_ok.calls
    assert "StartPage" in wp_ok.calls
    assert "EndPage" in wp_ok.calls
    assert "EndDoc" in wp_ok.calls
    assert "AbortDoc" not in wp_ok.calls
    assert wg_ok.draw_flags and all(f & 0x0800 for f in wg_ok.draw_flags)  # DT_NOPREFIX
    assert "DeleteDC" in wg_ok.calls

    # DrawText hatasında AbortDoc çağrılmalı, EndDoc çağrılmamalı ve kaynaklar temizlenmeli
    wp_fail = FakeWin32Print()
    wg_fail = FakeWin32Gui(fail_draw=True)
    monkeypatch.setattr(pb, "win32print", wp_fail)
    monkeypatch.setattr(pb, "win32gui", wg_fail)
    with pytest.raises(RuntimeError, match="GDI draw failed"):
        pb.ReceiptEngine.print_gdi_short_receipt(
            "Perkon Q800", "PİLİÇBOX\nHata", pb.DEFAULT_SETTINGS, "GDI Fail"
        )
    assert "AbortDoc" in wp_fail.calls
    assert "EndDoc" not in wp_fail.calls
    assert "DeleteDC" in wg_fail.calls


def test_receipt_preview_dialog_v23_modes_ui(tmp_path: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        sm = pb.SettingsManager(tmp_path / pb.SETTINGS_FILENAME)
        dlg = pb.ReceiptPreviewDialog(root, sm, order=None)
        root.update_idletasks()
        assert dlg.mode_var.get() == pb.PRINT_MODE_RAW
        assert str(dlg.codepage_combo.cget("state")) == "readonly"

        # GDI moduna geçiş: RAW-only kontroller pasif olmalı
        dlg.mode_var.set(pb.PRINT_MODE_GDI)
        dlg._on_mode_change()
        root.update_idletasks()
        assert str(dlg.codepage_combo.cget("state")) == "disabled"
        assert str(dlg.cut_cmd_combo.cget("state")) == "disabled"
        cfg_gdi = dlg._save_settings()
        assert cfg_gdi["yazdirma_modu"] == pb.PRINT_MODE_GDI

        # TCP moduna geçiş: IP / Port alanları kaydedilmeli
        dlg.mode_var.set(pb.PRINT_MODE_TCP)
        dlg.ip_var.set("192.168.1.210")
        dlg.port_var.set("9100")
        dlg.cut_cmd_var.set("GS V 1 (Kısmi Kes - Alternatif)")
        dlg.trailing_reset_var.set(True)
        dlg._on_mode_change()
        root.update_idletasks()
        assert str(dlg.codepage_combo.cget("state")) == "readonly"
        cfg_tcp = dlg._save_settings()
        assert cfg_tcp["yazdirma_modu"] == pb.PRINT_MODE_TCP
        assert cfg_tcp["yazici_ip"] == "192.168.1.210"
        assert cfg_tcp["yazici_port"] == 9100
        assert cfg_tcp["kesme_komutu"] == "GS V 1 (Kısmi Kes - Alternatif)"
        assert cfg_tcp["son_reset_gonder"] is True

        reloaded = pb.SettingsManager(tmp_path / pb.SETTINGS_FILENAME)
        assert reloaded.get("yazdirma_modu") == pb.PRINT_MODE_TCP
        assert reloaded.get("yazici_ip") == "192.168.1.210"
        assert reloaded.get("son_reset_gonder") is True
        dlg.destroy()
    finally:
        root.destroy()


# ---------------------------------------------------------------------------
# v2.4.0 Sağ Tık Hızlı İşlem / Tahsilat ve Parçalı Ödeme Testleri
# ---------------------------------------------------------------------------

def test_quick_payment_update_and_split_breakdown() -> None:
    import json

    partial_order = {
        "id": 1,
        "musteri_adi": "Zeynep Arslan",
        "toplam_tutar": 1980.0,
        "ucret_durumu": "Bir kısmı alındı",
        "odeme_yontemi": "IBAN",
        "odeme_detayi": "",
        "alinan_miktar": 500.0,
        "teslim_durumu": "Bekliyor",
    }

    # 1) Kısmi (500 IBAN) + kalan (1480 Nakit) + bitir → Alındı, IBAN + Nakit, Teslim Edildi
    u1 = pb.apply_quick_payment_update(
        partial_order, extra_amount=1480.0, extra_method="Nakit", initial_method="IBAN", finish_order=True
    )
    assert u1["ucret_durumu"] == "Alındı"
    assert u1["alinan_miktar"] == 1980.0
    assert u1["odeme_yontemi"] == "IBAN + Nakit"
    assert json.loads(str(u1["odeme_detayi"])) == {"IBAN": 500.0, "Nakit": 1480.0}
    assert u1["teslim_durumu"] == "Teslim Edildi"
    assert pb.compute_order_payment_breakdown(u1) == {"IBAN": 500.0, "Nakit": 1480.0}

    # 2) Kısmi (500 Kart) + kalan (1000 Kart) → tek yöntem Kart, odeme_detayi boş
    partial_kart = {**partial_order, "toplam_tutar": 1500.0, "odeme_yontemi": "Kart"}
    u2 = pb.apply_quick_payment_update(
        partial_kart, extra_amount=1000.0, extra_method="Kart", initial_method="Kart", finish_order=False
    )
    assert u2["ucret_durumu"] == "Alındı"
    assert u2["odeme_yontemi"] == "Kart"
    assert u2["odeme_detayi"] == ""
    assert u2["teslim_durumu"] == "Bekliyor"

    # 3) Kısmi (500 Nakit) → ilk yöntemi Kart yap, ek tahsilat 0 → Bir kısmı alındı, Kart, 500
    partial_nakit = {**partial_order, "odeme_yontemi": "Nakit"}
    u3 = pb.apply_quick_payment_update(
        partial_nakit, extra_amount=0.0, extra_method="Nakit", initial_method="Kart", finish_order=False
    )
    assert u3["ucret_durumu"] == "Bir kısmı alındı"
    assert u3["odeme_yontemi"] == "Kart"
    assert u3["alinan_miktar"] == 500.0
    assert u3["odeme_detayi"] == ""

    # 4) Kısmi (500 IBAN) + kısmi (400 Kart) + bitirme → Bir kısmı alındı, 900, IBAN + Kart
    partial_1500 = {**partial_order, "toplam_tutar": 1500.0}
    u4 = pb.apply_quick_payment_update(
        partial_1500, extra_amount=400.0, extra_method="Kart", initial_method="IBAN", finish_order=False
    )
    assert u4["ucret_durumu"] == "Bir kısmı alındı"
    assert u4["alinan_miktar"] == 900.0
    assert u4["odeme_yontemi"] == "IBAN + Kart"
    assert json.loads(str(u4["odeme_detayi"])) == {"IBAN": 500.0, "Kart": 400.0}

    # 5) Fazla ödeme ValueError vermeli
    with pytest.raises(ValueError, match="fazla"):
        pb.apply_quick_payment_update(partial_order, extra_amount=1500.0, extra_method="Nakit")

    # 6) Alınmadı + tam Kart + bitir
    unpaid = {
        "id": 2,
        "toplam_tutar": 650.0,
        "ucret_durumu": "Alınmadı",
        "odeme_yontemi": "",
        "odeme_detayi": "",
        "alinan_miktar": 0.0,
        "teslim_durumu": "Bekliyor",
    }
    u6 = pb.apply_quick_payment_update(unpaid, extra_amount=650.0, extra_method="Kart", finish_order=True)
    assert u6["ucret_durumu"] == "Alındı"
    assert u6["odeme_yontemi"] == "Kart"
    assert u6["alinan_miktar"] == 650.0
    assert u6["teslim_durumu"] == "Teslim Edildi"

    # 7) Ödenmiş sipariş → sadece teslim edildi olarak bitir
    paid = {
        "id": 3,
        "toplam_tutar": 1100.0,
        "ucret_durumu": "Alındı",
        "odeme_yontemi": "Nakit",
        "odeme_detayi": "",
        "alinan_miktar": 1100.0,
        "teslim_durumu": "Bekliyor",
    }
    u7 = pb.apply_quick_payment_update(paid, extra_amount=0.0, extra_method="Nakit", finish_order=True)
    assert u7["ucret_durumu"] == "Alındı"
    assert u7["odeme_yontemi"] == "Nakit"
    assert u7["alinan_miktar"] == 1100.0
    assert u7["teslim_durumu"] == "Teslim Edildi"


def test_sqlite_migration_odeme_detayi_and_split_kpi(tmp_path: Path) -> None:
    import json
    import sqlite3

    db_path = tmp_path / pb.DB_FILENAME
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE siparisler (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            musteri_adi TEXT NOT NULL,
            telefon TEXT DEFAULT '',
            siparis_detayi TEXT NOT NULL,
            teslim_sekli TEXT NOT NULL DEFAULT 'Gel-Al',
            adres TEXT DEFAULT '',
            teslim_tarihi TEXT NOT NULL,
            teslim_saati TEXT NOT NULL,
            toplam_tutar REAL NOT NULL DEFAULT 0,
            ucret_durumu TEXT NOT NULL DEFAULT 'Alınmadı',
            odeme_yontemi TEXT DEFAULT '',
            alinan_miktar REAL NOT NULL DEFAULT 0,
            not_bilgisi TEXT DEFAULT '',
            teslim_durumu TEXT NOT NULL DEFAULT 'Bekliyor',
            olusturma_zamani TEXT NOT NULL,
            guncelleme_zamani TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO siparisler (
            musteri_adi, telefon, siparis_detayi, teslim_sekli, adres,
            teslim_tarihi, teslim_saati, toplam_tutar, ucret_durumu,
            odeme_yontemi, alinan_miktar, not_bilgisi, teslim_durumu,
            olusturma_zamani, guncelleme_zamani
        ) VALUES (
            'Eski Müşteri', '0532 111 22 33', '1 x Yılbaşı Menü', 'Gel-Al', '',
            '31.12.2026', '18.00', 1980.0, 'Bir kısmı alındı',
            'IBAN', 500.0, '', 'Bekliyor', '26.12.2026 10:00:00', '26.12.2026 10:00:00'
        )
        """
    )
    conn.commit()
    conn.close()

    root = tk.Tk()
    root.withdraw()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        cols = {str(r["name"]) for r in app.db.conn.execute("PRAGMA table_info(siparisler)").fetchall()}
        assert "odeme_detayi" in cols

        order = app.db.list_orders()[0]
        oid = int(order["id"])
        split = pb.apply_quick_payment_update(
            order, extra_amount=1480.0, extra_method="Nakit", initial_method="IBAN", finish_order=True
        )
        app.db.update_order(oid, split)
        app.refresh_orders()

        # KPI kırılımı: IBAN 500,00 ₺ ve Nakit 1.480,00 ₺
        assert app.method_vars["IBAN"].get() == "500,00 ₺"
        assert app.method_vars["Nakit"].get() == "1.480,00 ₺"
        assert app.method_vars["Kart"].get() == "0,00 ₺"

        # Filtreleme: hem IBAN hem Nakit filtresinde görünmeli
        app.filter_odeme_var.set("IBAN")
        assert len(app._get_filtered_orders()) == 1
        app.filter_odeme_var.set("Nakit")
        assert len(app._get_filtered_orders()) == 1
        app.filter_odeme_var.set("Kart")
        assert len(app._get_filtered_orders()) == 0
        app.filter_odeme_var.set("Tümü")

        # Sol formda ödeme alanı değiştirilmeden not güncellenirse odeme_detayi korunmalı
        app.load_order_into_form(app.db.get_order(oid))
        app.not_var.set("Güncel not")
        app.save_order()
        saved = app.db.get_order(oid)
        assert saved is not None
        assert saved["odeme_yontemi"] == "IBAN + Nakit"
        assert json.loads(str(saved["odeme_detayi"])) == {"IBAN": 500.0, "Nakit": 1480.0}
        assert saved["not_bilgisi"] == "Güncel not"

        app.db.close()
    finally:
        root.destroy()


def test_order_quick_action_dialog_ui_flows(tmp_path: Path, monkeypatch) -> None:
    import json
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)

        # 1) Kısmi ödeme siparişi: kalan 1.480,00 TL önceden dolu gelmeli
        oid_partial = app.db.add_order(
            {
                "musteri_adi": "Zeynep Arslan",
                "telefon": "0533 202 30 40",
                "siparis_detayi": "1 x Yılbaşı Menü\n1 x Tam Tavuk Çevirme",
                "teslim_sekli": "Paket",
                "kurye_bolgesi": "Gümüştepe - Çekirge - Doburca",
                "kurye_ucreti": 250.0,
                "adres": "Çekirge Cad. No:14",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.00",
                "toplam_tutar": 1980.0,
                "ucret_durumu": "Bir kısmı alındı",
                "odeme_yontemi": "IBAN",
                "alinan_miktar": 500.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        # 2) Ödenmiş sipariş
        oid_paid = app.db.add_order(
            {
                "musteri_adi": "Ahmet Kaya",
                "telefon": "0532 101 20 30",
                "siparis_detayi": "1 x Yılbaşı Menü",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "17.30",
                "toplam_tutar": 1100.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Kart",
                "alinan_miktar": 1100.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        app.refresh_orders()

        # Kısmi ödeme → ilk yöntemi Kart, ek tahsilatı 480,00 Nakit yapıp Kaydet (bitirme)
        dlg = app.open_quick_action_dialog(app.db.get_order(oid_partial))
        root.update_idletasks()
        assert dlg.extra_amount_var.get() == "1.480,00"
        dlg.initial_method_var.set("Kart")
        dlg.extra_amount_var.set("480,00")
        dlg.extra_method_var.set("Nakit")
        dlg._save_only()
        after_save = app.db.get_order(oid_partial)
        assert after_save is not None
        assert after_save["ucret_durumu"] == "Bir kısmı alındı"
        assert after_save["alinan_miktar"] == 980.0
        assert after_save["odeme_yontemi"] == "Kart + Nakit"
        assert json.loads(str(after_save["odeme_detayi"])) == {"Kart": 500.0, "Nakit": 480.0}
        assert after_save["teslim_durumu"] == "Bekliyor"

        # Tekrar aç → kalan 1.000,00 TL'yi IBAN ile alıp Siparişi Bitir
        dlg2 = app.open_quick_action_dialog(after_save)
        root.update_idletasks()
        assert dlg2.extra_amount_var.get() == "1.000,00"
        dlg2.extra_method_var.set("IBAN")
        dlg2._finish_order()
        after_finish = app.db.get_order(oid_partial)
        assert after_finish is not None
        assert after_finish["ucret_durumu"] == "Alındı"
        assert after_finish["alinan_miktar"] == 1980.0
        assert after_finish["teslim_durumu"] == "Teslim Edildi"
        assert json.loads(str(after_finish["odeme_detayi"])) == {
            "Kart": 500.0,
            "Nakit": 480.0,
            "IBAN": 1000.0,
        }

        # Ödenmiş sipariş → Siparişi Bitir → Bekliyor Yap
        dlg_paid = app.open_quick_action_dialog(app.db.get_order(oid_paid))
        dlg_paid._finish_order()
        assert app.db.get_order(oid_paid)["teslim_durumu"] == "Teslim Edildi"
        dlg_reopen = app.open_quick_action_dialog(app.db.get_order(oid_paid))
        dlg_reopen._reopen_delivery()
        assert app.db.get_order(oid_paid)["teslim_durumu"] == "Bekliyor"

        # Siparişi Düzenle → sol forma yüklenmeli
        dlg_edit = app.open_quick_action_dialog(app.db.get_order(oid_paid))
        dlg_edit._edit_full()
        assert app.editing_order_id == oid_paid

        # Siparişi Sil → DB'den silinmeli ve sol form temizlenmeli
        monkeypatch.setattr(messagebox, "askyesno", lambda *_a, **_kw: True)
        dlg_del = app.open_quick_action_dialog(app.db.get_order(oid_paid))
        dlg_del._delete_order()
        assert app.db.get_order(oid_paid) is None
        assert app.editing_order_id is None

        app.db.close()
    finally:
        root.destroy()


# ---------------------------------------------------------------------------
# v2.5.0 Gün Sonu Kasa Kapanış Raporu (Z-Raporu) Testleri
# ---------------------------------------------------------------------------

def _make_eod_sample_orders() -> list[dict[str, object]]:
    import json

    return [
        {
            "id": 1,
            "musteri_adi": "Ahmet Kaya",
            "telefon": "0532 101 20 30",
            "siparis_detayi": "2 x Yılbaşı Menü (2.200,00 TL)",
            "teslim_sekli": "Gel-Al",
            "kurye_bolgesi": "",
            "kurye_ucreti": 0.0,
            "adres": "",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "17.30",
            "toplam_tutar": 2200.0,
            "ucret_durumu": "Alındı",
            "odeme_yontemi": "Kart",
            "odeme_detayi": "",
            "alinan_miktar": 2200.0,
            "teslim_durumu": "Teslim Edildi",
        },
        {
            "id": 2,
            "musteri_adi": "Zeynep Arslan",
            "telefon": "0533 202 30 40",
            "siparis_detayi": "1 x Yılbaşı Menü\n1 x Tam Tavuk Çevirme (450,00 TL)\nÖzel sos paketi",
            "teslim_sekli": "Paket",
            "kurye_bolgesi": "Gümüştepe - Çekirge - Doburca",
            "kurye_ucreti": 250.0,
            "adres": "Çekirge Cad. No:14",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.00",
            "toplam_tutar": 1800.0,
            "ucret_durumu": "Alındı",
            "odeme_yontemi": "IBAN + Nakit",
            "odeme_detayi": json.dumps({"IBAN": 800.0, "Nakit": 1000.0}),
            "alinan_miktar": 1800.0,
            "teslim_durumu": "Teslim Edildi",
        },
        {
            "id": 3,
            "musteri_adi": "Mehmet Demir",
            "telefon": "0542 303 40 50",
            "siparis_detayi": "1 x Tam Tavuk Çevirme (450,00 TL)\n2 x İç Pilav (360,00 TL)",
            "teslim_sekli": "Paket",
            "kurye_bolgesi": "Özlüce - Altınşehir - 23 Nisan",
            "kurye_ucreti": 300.0,
            "adres": "Özlüce Mah. No:8",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "19.00",
            "toplam_tutar": 1110.0,
            "ucret_durumu": "Bir kısmı alındı",
            "odeme_yontemi": "Nakit",
            "odeme_detayi": "",
            "alinan_miktar": 500.0,
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 4,
            "musteri_adi": "Selin Aydın",
            "telefon": "0535 606 70 80",
            "siparis_detayi": "1 x Yarım Tavuk (250,00 TL)",
            "teslim_sekli": "Gel-Al",
            "kurye_bolgesi": "",
            "kurye_ucreti": 0.0,
            "adres": "",
            "teslim_tarihi": "01.01.2027",
            "teslim_saati": "13.00",
            "toplam_tutar": 250.0,
            "ucret_durumu": "Alınmadı",
            "odeme_yontemi": "",
            "odeme_detayi": "",
            "alinan_miktar": 0.0,
            "teslim_durumu": "Bekliyor",
        },
    ]


def test_end_of_day_report_aggregation_and_split_payments() -> None:
    catalog = [
        {"id": 1, "ad": "Yılbaşı Menü", "fiyat": 1100.0, "sira": 1},
        {"id": 2, "ad": "Tam Tavuk Çevirme", "fiyat": 450.0, "sira": 2},
        {"id": 3, "ad": "Yarım Tavuk", "fiyat": 250.0, "sira": 3},
        {"id": 4, "ad": "İç Pilav", "fiyat": 180.0, "sira": 4},
    ]
    orders = _make_eod_sample_orders()

    # 31.12.2026 tüm siparişler
    r = pb.build_end_of_day_report(orders, target_date="31.12.2026", products_cache=catalog, only_delivered=False)
    assert r["total_orders"] == 3
    assert r["delivered_count"] == 2
    assert r["pending_count"] == 1
    assert r["gel_al_count"] == 1
    assert r["paket_count"] == 2
    assert r["paid_count"] == 2
    assert r["partial_count"] == 1
    assert r["unpaid_count"] == 0
    assert r["total_sales"] == 5110.0
    assert r["total_collected"] == 4500.0
    assert r["total_remaining"] == 610.0
    assert r["courier_fee_total"] == 550.0
    assert r["method_totals"] == {"Nakit": 1500.0, "Kart": 2200.0, "IBAN": 800.0}
    assert r["unassigned_collected"] == 0.0
    assert r["product_sales"] == [
        {"name": "Yılbaşı Menü", "qty": 3, "revenue": 3300.0},
        {"name": "Tam Tavuk Çevirme", "qty": 2, "revenue": 900.0},
        {"name": "İç Pilav", "qty": 2, "revenue": 360.0},
    ]
    assert len(r["custom_lines"]) == 1
    assert len(r["unpaid_orders"]) == 1
    assert r["unpaid_orders"][0]["id"] == 3
    assert r["unpaid_orders"][0]["kalan"] == 610.0
    assert len(r["courier_zones"]) == 2

    # Sadece Teslim Edilenler
    r_del = pb.build_end_of_day_report(orders, target_date="31.12.2026", products_cache=catalog, only_delivered=True)
    assert r_del["total_orders"] == 2
    assert r_del["total_sales"] == 4000.0
    assert r_del["total_remaining"] == 0.0
    assert r_del["method_totals"] == {"Nakit": 1000.0, "Kart": 2200.0, "IBAN": 800.0}
    assert r_del["unpaid_orders"] == []

    # Tümü tarihi (01.01.2027 dahil)
    r_all = pb.build_end_of_day_report(orders, target_date="Tümü", products_cache=catalog, only_delivered=False)
    assert r_all["total_orders"] == 4
    assert r_all["total_sales"] == 5360.0
    assert r_all["total_remaining"] == 860.0


def test_end_of_day_receipt_width_and_csv_export(tmp_path: Path) -> None:
    catalog = [
        {"id": 1, "ad": "Yılbaşı Menü", "fiyat": 1100.0, "sira": 1},
        {"id": 2, "ad": "Tam Tavuk Çevirme", "fiyat": 450.0, "sira": 2},
        {"id": 3, "ad": "İç Pilav", "fiyat": 180.0, "sira": 4},
    ]
    report = pb.build_end_of_day_report(
        _make_eod_sample_orders(), target_date="31.12.2026", products_cache=catalog
    )

    for width in (32, 42, 48):
        cfg = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": width}
        txt = pb.ReceiptEngine.format_end_of_day_receipt_text(report, cfg)
        assert "₺" not in txt
        assert "GÜN SONU RAPORU" in txt
        assert "5.110,00 TL" in txt
        assert "Mehmet Demir" in txt
        for line in txt.splitlines():
            assert len(line) <= width, f"EOD line exceeds {width}: {line!r}"
        raw = pb.ReceiptEngine.build_escpos_bytes(txt, cfg)
        assert b"\x0c" not in raw

    cfg_ascii = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": 32, "turkce_ascii_cevir": True}
    txt_ascii = pb.ReceiptEngine.format_end_of_day_receipt_text(report, cfg_ascii)
    txt_ascii.encode("ascii", errors="strict")

    csv_path = tmp_path / "gun_sonu.csv"
    pb.export_end_of_day_csv(report, csv_path)
    raw_bytes = csv_path.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    csv_text = raw_bytes.decode("utf-8-sig")
    assert "GÜN SONU ÖZETİ;Değer" in csv_text
    assert "ÜRÜN SATIŞ DAĞILIMI" in csv_text
    assert "KURYE BÖLGE ÖZETİ" in csv_text
    assert "AÇIK KALAN HESAPLAR" in csv_text
    assert "5.110,00" in csv_text
    assert "Yılbaşı Menü;3;3.300,00" in csv_text
    assert "#0003;31.12.2026;19.00;Mehmet Demir" in csv_text


def test_end_of_day_report_dialog_ui_smoke(tmp_path: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        for o in _make_eod_sample_orders():
            app.db.add_order(o)
        app.refresh_orders()
        app.filter_tarih_var.set("31.12.2026")

        dlg = app.open_end_of_day_report()
        root.update_idletasks()
        assert dlg.date_var.get() == "31.12.2026"
        assert dlg.kpi_vars["sales"].get() == "5.110,00 ₺"
        assert dlg.kpi_vars["collected"].get() == "4.500,00 ₺"
        assert dlg.kpi_vars["remaining"].get() == "610,00 ₺"
        assert dlg.kpi_vars["courier"].get() == "550,00 ₺"
        assert dlg.method_vars["Nakit"].get() == "1.500,00 ₺"
        assert dlg.method_vars["Kart"].get() == "2.200,00 ₺"
        assert dlg.method_vars["IBAN"].get() == "800,00 ₺"
        assert len(dlg.product_tree.get_children()) == 3
        assert len(dlg.unpaid_tree.get_children()) == 1
        assert "5.110,00 TL" in dlg.preview_text.get("1.0", "end")

        # Kapsam geçişi: Sadece Teslim Edilenler
        dlg.scope_var.set("delivered")
        root.update_idletasks()
        assert dlg.kpi_vars["sales"].get() == "4.000,00 ₺"
        assert len(dlg.unpaid_tree.get_children()) == 0
        assert "Teslim Edilenler" in dlg.preview_text.get("1.0", "end")

        # Tarih geçişi: Tümü
        dlg.scope_var.set("all")
        dlg.date_var.set("Tümü")
        root.update_idletasks()
        assert dlg.kpi_vars["sales"].get() == "5.360,00 ₺"
        assert len(dlg.unpaid_tree.get_children()) == 2

        dlg.destroy()
        app.db.close()
    finally:
        root.destroy()


# ---------------------------------------------------------------------------
# v2.6.0 Uzaktan Güncelleme (GitHub Releases / HTTPS + SHA-256) Testleri
# ---------------------------------------------------------------------------

def test_version_parsing_and_manifest_validation(tmp_path: Path) -> None:
    assert pb.parse_version_tuple("v2.10.1") == (2, 10, 1)
    assert pb.parse_version_tuple("2.6") == (2, 6)
    assert pb.is_newer_version("v2.6.0", "2.5.0") is True
    assert pb.is_newer_version("2.10.0", "2.6.0") is True
    assert pb.is_newer_version("2.6", "2.6.0") is False
    assert pb.is_newer_version("2.5.9", "2.6.0") is False

    # URL doğrulama: yalnızca HTTPS (veya test için yerel HTTP)
    assert pb.UpdateManager.resolve_manifest_url({}) == pb.DEFAULT_UPDATE_MANIFEST_URL
    assert (
        pb.DEFAULT_UPDATE_MANIFEST_URL
        == "https://raw.githubusercontent.com/Erenugr/pilicbox-siparis/main/version.json"
    )
    assert (
        pb.UpdateManager.validate_url(
            "https://github.com/pilicbox/pilicbox-siparis/releases/latest/download/version.json"
        )
        .startswith("https://")
    )
    assert pb.UpdateManager.validate_url("http://127.0.0.1:8080/version.json", allow_local_http=True)
    for bad_url in ("", "http://example.com/version.json", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            pb.UpdateManager.validate_url(bad_url)

    # build_release_manifest & parse_manifest
    script_file = tmp_path / "pilicbox_siparis.py"
    script_file.write_text("APP_VERSION = '2.7.0'\n", encoding="utf-8")
    inst_file = tmp_path / "PilicBox_Kurulum_v2.7.exe"
    inst_file.write_bytes(b"MZfakeinstaller")

    built = pb.UpdateManager.build_release_manifest(
        version="2.7.0",
        script_path=script_file,
        repo_slug="ornek/pilicbox-siparis",
        notes=["Yeni özellik 1", "Hata düzeltmesi 2"],
        installer_path=inst_file,
        released_at="29.12.2026",
    )
    assert built["script_sha256"] == pb.UpdateManager.compute_file_sha256(script_file)
    assert built["installer_sha256"] == pb.UpdateManager.compute_file_sha256(inst_file)

    built_raw = pb.UpdateManager.build_release_manifest(
        version="2.7.0",
        script_path=script_file,
        repo_slug="ornek/pilicbox-siparis",
        notes=["Raw kanal testi"],
        channel="raw",
    )
    assert (
        built_raw["script_url"]
        == "https://raw.githubusercontent.com/ornek/pilicbox-siparis/v2.7.0/pilicbox_siparis.py"
    )

    parsed_script = pb.UpdateManager.parse_manifest(built, current_version="2.6.0", is_frozen=False)
    assert parsed_script["has_update"] is True
    assert parsed_script["apply_mode"] == "script"
    assert len(parsed_script["notes"]) == 2

    parsed_frozen = pb.UpdateManager.parse_manifest(built, current_version="2.6.0", is_frozen=True)
    assert parsed_frozen["apply_mode"] == "installer"

    # Güncelleme varken indirme/SHA eksikse ValueError vermeli
    with pytest.raises(ValueError):
        pb.UpdateManager.parse_manifest({"version": "9.9.9"}, current_version="2.6.0")


def test_update_manager_script_update_sha256_and_syntax_guard(tmp_path: Path) -> None:
    import functools
    import hashlib
    import http.server
    import json
    import threading

    srv_dir = tmp_path / "server"
    srv_dir.mkdir()
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    backup_dir = app_dir / pb.BACKUP_DIRNAME

    orig_script = app_dir / "pilicbox_siparis.py"
    orig_script.write_text("# old version\nAPP_VERSION = '2.6.0'\n", encoding="utf-8")

    db = pb.OrderDatabase(app_dir / pb.DB_FILENAME, backup_dir)
    db.add_order(
        {
            "musteri_adi": "Test Müşteri",
            "telefon": "0532 000 00 00",
            "siparis_detayi": "1 x Yılbaşı Menü",
            "teslim_sekli": "Gel-Al",
            "adres": "",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.00",
            "toplam_tutar": 1100.0,
            "ucret_durumu": "Alındı",
            "odeme_yontemi": "Nakit",
            "alinan_miktar": 1100.0,
            "not_bilgisi": "",
            "teslim_durumu": "Bekliyor",
        }
    )

    good_code = "# new version\nAPP_VERSION = '2.7.0'\n".encode("utf-8")
    good_sha = hashlib.sha256(good_code).hexdigest()
    (srv_dir / "good.py").write_bytes(good_code)

    bad_syntax_code = b"def broken(:\n    pass\n"
    bad_syntax_sha = hashlib.sha256(bad_syntax_code).hexdigest()
    (srv_dir / "syntax_err.py").write_bytes(bad_syntax_code)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

    handler = functools.partial(QuietHandler, directory=str(srv_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    try:
        (srv_dir / "version.json").write_text(
            json.dumps(
                {
                    "version": "2.7.0",
                    "released_at": "29.12.2026",
                    "mode": "script",
                    "notes": ["Uzaktan güncelleme testi"],
                    "script_url": f"{base_url}/good.py",
                    "script_sha256": good_sha,
                }
            ),
            encoding="utf-8",
        )

        # 1) Başarılı güncelleme + DB yedek + .py.bak + progress callback
        progress_hits: list[tuple[int, int]] = []
        manifest = pb.UpdateManager.fetch_manifest(
            f"{base_url}/version.json",
            current_version="2.6.0",
            allow_local_http=True,
        )
        assert manifest["has_update"] is True
        res = pb.UpdateManager.apply_script_update(
            manifest,
            app_dir,
            db=db,
            progress_cb=lambda d, t: progress_hits.append((d, t)),
            allow_local_http=True,
        )
        assert res["version"] == "2.7.0"
        assert orig_script.read_bytes() == good_code
        assert (app_dir / "pilicbox_siparis.py.bak").read_text(encoding="utf-8").startswith("# old version")
        assert list(backup_dir.glob("pilicbox_yedek_*.db"))
        assert progress_hits

        # 2) SHA-256 uyuşmazlığı: mevcut dosya korunmalı, .new temizlenmeli
        orig_script.write_text("# safe\n", encoding="utf-8")
        bad_sha_manifest = {
            **manifest,
            "script_sha256": "0" * 64,
        }
        with pytest.raises(RuntimeError, match="SHA-256"):
            pb.UpdateManager.apply_script_update(bad_sha_manifest, app_dir, allow_local_http=True)
        assert orig_script.read_text(encoding="utf-8") == "# safe\n"
        assert not (app_dir / "pilicbox_siparis.py.new").exists()

        # 3) Geçerli SHA-256 ama bozuk Python sözdizimi: mevcut dosya korunmalı
        syntax_manifest = {
            **manifest,
            "script_url": f"{base_url}/syntax_err.py",
            "script_sha256": bad_syntax_sha,
        }
        with pytest.raises(RuntimeError, match="sözdizimi"):
            pb.UpdateManager.apply_script_update(syntax_manifest, app_dir, allow_local_http=True)
        assert orig_script.read_text(encoding="utf-8") == "# safe\n"
        assert not (app_dir / "pilicbox_siparis.py.new").exists()
    finally:
        server.shutdown()
        server.server_close()
        th.join(timeout=3.0)
        db.close()


def test_update_dialog_ui_and_silent_badge(tmp_path: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        sample_manifest = {
            "version": "2.7.0",
            "current_version": pb.APP_VERSION,
            "has_update": True,
            "released_at": "29.12.2026",
            "mode": "script",
            "apply_mode": "script",
            "notes": [
                "Yeni özellik: Uzaktan tek tık güncelleme",
                "Performans ve yazıcı iyileştirmeleri",
            ],
            "script_url": "https://github.com/ornek/pilicbox-siparis/releases/download/v2.7.0/pilicbox_siparis.py",
            "script_sha256": "a" * 64,
            "installer_url": "",
            "installer_sha256": "",
        }

        # Sessiz kontrol güncelleme bulduğunda üst buton altın rozete dönmeli
        app._on_silent_update_found(sample_manifest)
        assert app.update_header_btn._text == "↺ v2.7.0"
        assert app.update_header_btn._variant == "gold"

        # UpdateDialog önyüklü manifest ile açıldığında ağa gitmeden göstermeli
        dlg = app.open_update_dialog(prefetched_manifest=sample_manifest, auto_check=False)
        root.update_idletasks()
        assert "v2.7.0" in str(dlg.status_lbl.cget("text"))
        assert "Uzaktan tek tık güncelleme" in dlg.notes_text.get("1.0", "end")
        assert dlg.apply_btn._state == "normal"

        # URL ayar kaydı SettingsManager'a yazılmalı
        test_url = "https://github.com/ornek/pilicbox-siparis/releases/latest/download/version.json"
        dlg.url_var.set(test_url)
        dlg.auto_check_var.set(False)
        saved_url = dlg._save_prefs()
        assert saved_url == test_url
        reloaded = pb.SettingsManager(tmp_path / pb.SETTINGS_FILENAME)
        assert reloaded.get("guncelleme_url") == test_url
        assert reloaded.get("otomatik_guncelleme_kontrol") is False

        dlg.destroy()
        app.db.close()
    finally:
        root.destroy()


def test_update_from_background_thread_sqlite_safe(tmp_path: Path) -> None:
    import functools
    import hashlib
    import http.server
    import threading

    srv_dir = tmp_path / "server"
    srv_dir.mkdir()
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    backup_dir = app_dir / pb.BACKUP_DIRNAME

    orig_script = app_dir / "pilicbox_siparis.py"
    orig_script.write_text("# old\nAPP_VERSION = '2.6.2'\n", encoding="utf-8")

    db = pb.OrderDatabase(app_dir / pb.DB_FILENAME, backup_dir)
    db.add_order(
        {
            "musteri_adi": "Thread Test",
            "telefon": "0532 111 22 33",
            "siparis_detayi": "1 x Yılbaşı Menü",
            "teslim_sekli": "Gel-Al",
            "adres": "",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.00",
            "toplam_tutar": 1100.0,
            "ucret_durumu": "Alındı",
            "odeme_yontemi": "Nakit",
            "alinan_miktar": 1100.0,
            "not_bilgisi": "",
            "teslim_durumu": "Bekliyor",
        }
    )

    new_code = "# new\nAPP_VERSION = '2.6.3'\n".encode("utf-8")
    new_sha = hashlib.sha256(new_code).hexdigest()
    (srv_dir / "new.py").write_bytes(new_code)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

    handler = functools.partial(QuietHandler, directory=str(srv_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    errors: list[BaseException] = []
    results: dict[str, object] = {}

    def _worker() -> None:
        try:
            bak_path = db.create_backup(max_backups=pb.MAX_BACKUPS)
            manifest = {
                "version": "2.6.3",
                "script_url": f"http://127.0.0.1:{port}/new.py",
                "script_sha256": new_sha,
            }
            res = pb.UpdateManager.apply_script_update(
                manifest,
                app_dir,
                db=db,
                allow_local_http=True,
            )
            results["bak_path"] = bak_path
            results["res"] = res
        except BaseException as exc:  # pragma: no cover - test assertion catches
            errors.append(exc)

    try:
        worker = threading.Thread(target=_worker, daemon=True)
        worker.start()
        worker.join(timeout=10.0)
        assert not worker.is_alive()
        assert errors == [], f"Unexpected background thread error: {errors}"
        assert orig_script.read_bytes() == new_code
        assert isinstance(results.get("bak_path"), Path) and results["bak_path"].exists()
        assert list(backup_dir.glob("pilicbox_yedek_*.db"))
    finally:
        server.shutdown()
        server.server_close()
        srv_thread.join(timeout=3.0)
        db.close()


def test_splash_screen_pack_playback_skip_and_settings(tmp_path: Path) -> None:
    import functools
    import http.server
    import json
    import shutil
    import threading
    import zipfile

    real_pack = Path(__file__).resolve().parent / pb.SPLASH_PACK_FILENAME
    assert real_pack.exists(), "pilicbox_splash.pack must exist next to script"
    parsed = pb.validate_splash_pack(real_pack)
    assert parsed is not None
    meta = parsed["meta"]
    assert meta["transparent"] is True
    assert meta["width"] >= 500
    assert meta["height"] >= 400
    assert parsed["has_audio"] is True
    assert len(parsed["frames"]) >= 100
    assert pb.UpdateManager.compute_file_sha256(real_pack) == pb.SPLASH_PACK_SHA256

    # Local HTTP ensure_splash_pack: valid SHA succeeds, mismatched SHA rejected, old valid pack auto-upgraded
    srv_dir = tmp_path / "srv"
    srv_dir.mkdir()
    shutil.copy2(real_pack, srv_dir / pb.SPLASH_PACK_FILENAME)
    dl_dir = tmp_path / "dl"
    dl_dir.mkdir()

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002
            pass

    handler = functools.partial(QuietHandler, directory=str(srv_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    try:
        bad_url = f"http://127.0.0.1:{port}/{pb.SPLASH_PACK_FILENAME}"
        assert (
            pb.ensure_splash_pack(
                dl_dir,
                allow_download=True,
                pack_url=bad_url,
                pack_sha256="0" * 64,
                allow_local_http=True,
            )
            is None
        )
        assert not (dl_dir / pb.SPLASH_PACK_FILENAME).exists()
        assert not (dl_dir / f"{pb.SPLASH_PACK_FILENAME}.tmp").exists()

        # Eski sürüm (geçerli ZIP ama farklı SHA-256) yerel paketi simüle et
        old_pack = dl_dir / pb.SPLASH_PACK_FILENAME
        with zipfile.ZipFile(old_pack, "w") as zf:
            zf.writestr("meta.json", json.dumps({"width": 320, "height": 180, "fps": 10, "duration": 1.0}))
            zf.writestr("frames/0000.png", b"\x89PNG\r\n\x1a\n")
        assert pb.UpdateManager.compute_file_sha256(old_pack) != pb.SPLASH_PACK_SHA256

        # Çevrimdışıyken/başarısızken eski geçerli paket korunmalı
        assert (
            pb.ensure_splash_pack(
                dl_dir,
                allow_download=True,
                pack_url=bad_url,
                pack_sha256="0" * 64,
                allow_local_http=True,
            )
            == old_pack
        )

        # Doğru SHA-256 ile eski paket otomatik yenisiyle değiştirilmeli
        got = pb.ensure_splash_pack(
            dl_dir,
            allow_download=True,
            pack_url=bad_url,
            pack_sha256=pb.SPLASH_PACK_SHA256,
            allow_local_http=True,
        )
        assert got == old_pack
        assert pb.UpdateManager.compute_file_sha256(got) == pb.SPLASH_PACK_SHA256
        # Cached hit without downloading
        assert pb.ensure_splash_pack(dl_dir, allow_download=False) == got
    finally:
        server.shutdown()
        server.server_close()
        srv_thread.join(timeout=3.0)

    # SplashScreen UI: yazısız, alt şeritsiz, çerçevesiz, _img_lbl ve temiz kapanış
    root = tk.Tk()
    root.withdraw()
    try:
        done_calls: list[bool] = []
        splash = pb.SplashScreen(
            root,
            app_dir=dl_dir,
            play_sound=False,
            on_complete=lambda: done_calls.append(True),
            allow_download=False,
        )
        root.update()
        assert not hasattr(splash, "_footer")
        assert not hasattr(splash, "_wait_frame")
        assert hasattr(splash, "_img_lbl")
        assert splash._zf is not None
        assert splash._photo is not None
        assert splash._last_idx >= 0
        splash._finish()
        root.update()
        assert done_calls == [True]
        assert splash._zf is None

        # UpdateDialog saves acilis_animasyonu and acilis_sesi
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        dlg = app.open_update_dialog(auto_check=False)
        dlg.splash_enabled_var.set(False)
        dlg.splash_sound_var.set(False)
        dlg._save_prefs()
        reloaded = pb.SettingsManager(tmp_path / pb.SETTINGS_FILENAME)
        assert reloaded.get("acilis_animasyonu") is False
        assert reloaded.get("acilis_sesi") is False
        dlg.destroy()
        app.db.close()
    finally:
        root.destroy()


def test_format_order_items_compact_and_kitchen_notes_plan() -> None:
    products = [
        {"id": 1, "ad": "Yılbaşı Menü", "fiyat": 1100.0},
        {"id": 2, "ad": "Tam Tavuk Çevirme", "fiyat": 450.0},
        {"id": 3, "ad": "İç Pilav", "fiyat": 180.0},
    ]
    compact = pb.format_order_items_compact(
        "2 x Yılbaşı Menü (2.200,00 TL)\n1 x iç pilav (180,00 TL)\nSos ayrı paket",
        products,
    )
    assert "2× Yılbaşı Menü" in compact
    assert "1× İç Pilav" in compact
    assert "Sos ayrı paket" in compact
    assert "TL" not in compact
    assert "(" not in compact

    fallback_raw = pb.format_order_items_compact("Özel not satırı\nİkinci satır", products)
    assert "Özel not satırı" in fallback_raw
    assert "İkinci satır" in fallback_raw

    orders = [
        {
            "id": 1,
            "musteri_adi": "Ali Yılmaz",
            "siparis_detayi": "1 x Yılbaşı Menü (1.100,00 TL)",
            "teslim_sekli": "Gel-Al",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "17.15",
            "not_bilgisi": "",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 2,
            "musteri_adi": "Veli Kaya",
            "siparis_detayi": "2 x Tam Tavuk Çevirme (900,00 TL)\n1 x İç Pilav (180,00 TL)",
            "teslim_sekli": "Paket",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.20",
            "not_bilgisi": "Az pişmiş olsun\nPilav ayrı konsun",
            "teslim_durumu": "Bekliyor",
        },
        {
            "id": 3,
            "musteri_adi": "Ayşe Demir",
            "siparis_detayi": "1 x Yılbaşı Menü (1.100,00 TL)",
            "teslim_sekli": "Gel-Al",
            "teslim_tarihi": "31.12.2026",
            "teslim_saati": "18.45",
            "not_bilgisi": "Sossuz",
            "teslim_durumu": "Bekliyor",
        },
    ]

    plan = pb.build_hourly_production_plan(
        orders, target_date="31.12.2026", only_pending=True, products_cache=products, slot_minutes=60
    )
    assert plan["total_notes"] == 2
    s17, s18 = plan["slots"]
    assert s17["slot_id"].startswith("31.12.2026|")
    assert s17["note_count"] == 0
    assert s17["kitchen_notes"] == []
    assert s18["note_count"] == 2
    assert [n["order_id"] for n in s18["kitchen_notes"]] == [2, 3]
    assert s18["kitchen_notes"][0]["musteri_adi"] == "Veli Kaya"
    assert s18["kitchen_notes"][0]["teslim_saati"] == "18.20"

    for width in (32, 42, 48):
        cfg = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": width}
        txt_with = pb.ReceiptEngine.format_kitchen_plan_receipt_text(plan, cfg, include_notes=True)
        assert "! Not #0002" in txt_with
        flat_with = " ".join(txt_with.split())
        assert "Az pişmiş olsun / Pilav ayrı konsun" in flat_with
        assert "! Not #0003" in txt_with
        for line in txt_with.splitlines():
            assert len(line) <= width, f"Kitchen note line exceeds {width}: {line!r}"
        txt_without = pb.ReceiptEngine.format_kitchen_plan_receipt_text(plan, cfg, include_notes=False)
        assert "! Not #" not in txt_without

    cfg_ascii = {**pb.DEFAULT_SETTINGS, "karakter_sayisi": 32, "turkce_ascii_cevir": True}
    txt_ascii = pb.ReceiptEngine.format_kitchen_plan_receipt_text(plan, cfg_ascii, include_notes=True)
    txt_ascii.encode("ascii", errors="strict")


def test_kitchen_plan_dialog_slot_drilldown_notes_and_actions(tmp_path: Path) -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        app = pb.PilicBoxApp(root, app_dir=tmp_path)
        oid_17 = app.db.add_order(
            {
                "musteri_adi": "Notsuz Müşteri",
                "telefon": "0532 100 00 01",
                "siparis_detayi": "1 x Tam Tavuk Çevirme (450,00 TL)",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "17.15",
                "toplam_tutar": 450.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Nakit",
                "alinan_miktar": 450.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        oid_18_a = app.db.add_order(
            {
                "musteri_adi": "Mehmet Can",
                "telefon": "0533 200 00 02",
                "siparis_detayi": "2 x Yılbaşı Menü (2.200,00 TL)\n1 x İç Pilav (180,00 TL)",
                "teslim_sekli": "Paket",
                "adres": "Nilüfer Cad. No:12",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.10",
                "toplam_tutar": 2580.0,
                "ucret_durumu": "Bir kısmı alındı",
                "odeme_yontemi": "Nakit",
                "alinan_miktar": 1000.0,
                "not_bilgisi": "Az pişmiş, pilav ayrı",
                "teslim_durumu": "Bekliyor",
            }
        )
        oid_18_b = app.db.add_order(
            {
                "musteri_adi": "Zeynep Ak",
                "telefon": "0534 300 00 03",
                "siparis_detayi": "1 x Yarım Tavuk (250,00 TL)",
                "teslim_sekli": "Gel-Al",
                "adres": "",
                "teslim_tarihi": "31.12.2026",
                "teslim_saati": "18.40",
                "toplam_tutar": 250.0,
                "ucret_durumu": "Alındı",
                "odeme_yontemi": "Kart",
                "alinan_miktar": 250.0,
                "not_bilgisi": "",
                "teslim_durumu": "Bekliyor",
            }
        )
        app.refresh_orders()

        changed_calls: list[bool] = []
        edited_orders: list[dict[str, object]] = []

        def _on_change() -> None:
            changed_calls.append(True)
            app._on_quick_action_changed()

        def _on_edit(o: dict[str, object]) -> None:
            edited_orders.append(o)
            app._on_quick_action_edit_full(o)

        kp = pb.KitchenPlanDialog(
            root,
            app.db,
            app.settings,
            initial_date="31.12.2026",
            on_change=_on_change,
            on_edit_order=_on_edit,
            on_order_deleted=app._on_quick_action_deleted,
        )
        root.update()

        slot_ids = list(kp.tree.get_children())
        assert len(slot_ids) == 2
        # İlk dilim (17.00 - 17.59, notsuz) otomatik seçilmeli
        assert kp.tree.selection()[0] == slot_ids[0]
        assert list(kp.detail_tree.get_children()) == [str(oid_17)]
        assert kp._slot_notes_lbl.winfo_manager() == ""
        assert "1× Tam Tavuk Çevirme" in kp._slot_summary_var.get()

        # İkinci dilime (18.00 - 18.59, notlu) geçince alt tablo ve vurgu şeridi güncellenmeli
        assert "has_note" in kp.tree.item(slot_ids[1], "tags")
        kp.tree.selection_set(slot_ids[1])
        kp._on_slot_selected()
        root.update()
        assert list(kp.detail_tree.get_children()) == [str(oid_18_a), str(oid_18_b)]
        assert "has_note" in kp.detail_tree.item(str(oid_18_a), "tags")
        assert kp._slot_notes_lbl.winfo_manager() == "pack"
        assert "Az pişmiş, pilav ayrı" in kp._slot_notes_var.get()
        assert "2× Yılbaşı Menü" in kp._slot_summary_var.get()
        assert "1× İç Pilav" in kp._slot_summary_var.get()
        assert "! Not #" in kp.preview_text.get("1.0", "end-1c")

        # Kalan borç uyarılı teslim etme
        kp.detail_tree.selection_set(str(oid_18_a))
        with mock.patch("pilicbox_siparis.messagebox.askyesno", return_value=True) as mock_ask:
            kp._toggle_selected_order_delivery()
            mock_ask.assert_called_once()
        assert changed_calls == [True]
        assert app.db.get_order(oid_18_a)["teslim_durumu"] == "Teslim Edildi"
        # "Sadece Bekleyen Siparişler" açık olduğu için artık 18.00 diliminde sadece oid_18_b kalmalı
        assert list(kp.detail_tree.get_children()) == [str(oid_18_b)]

        # Hızlı işlem -> Tam düzenle akışı TclError vermeden KitchenPlanDialog'u kapatıp ana formu doldurmalı
        kp.detail_tree.selection_set(str(oid_18_b))
        orig_wait = kp.wait_window

        def _fake_wait(dlg: tk.Toplevel) -> None:
            assert isinstance(dlg, pb.OrderQuickActionDialog)
            root.after(20, dlg._edit_full)
            orig_wait(dlg)

        with mock.patch.object(kp, "wait_window", side_effect=_fake_wait):
            kp._open_selected_order_quick_action()
        root.update()
        assert not kp.winfo_exists()
        assert len(edited_orders) == 1
        assert int(edited_orders[0]["id"]) == oid_18_b
        assert app.editing_order_id == oid_18_b

        app.db.close()
    finally:
        root.destroy()


