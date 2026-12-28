#!/usr/bin/env python3
"""Unit tests cho phone_i18n.py (đa ngôn ngữ Tiếng Việt / Tiếng Anh & lưu cấu hình)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import phone_i18n as i18n


class TestPhoneI18n(unittest.TestCase):
    def test_vi_and_en_keys_match_completely(self) -> None:
        vi_keys = set(i18n.TRANSLATIONS["vi"].keys())
        en_keys = set(i18n.TRANSLATIONS["en"].keys())
        self.assertEqual(vi_keys, en_keys, f"Mismatched keys: {vi_keys ^ en_keys}")
        self.assertGreater(len(vi_keys), 100)

    def test_tr_formatting_and_fallback(self) -> None:
        self.assertEqual(i18n.tr("btn_rm_selected", "vi", count=5), "Gỡ đã chọn (5)")
        self.assertEqual(i18n.tr("btn_rm_selected", "en", count=5), "Remove (5)")
        self.assertEqual(i18n.tr("unknown_key_xyz", "en"), "unknown_key_xyz")
        # Ngôn ngữ lạ tự fallback về Tiếng Việt
        self.assertEqual(i18n.tr("nav_overview", "fr"), "Tổng quan")

    def test_save_and_load_language_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "settings.json"
            self.assertEqual(i18n.load_language(sp), "vi")
            self.assertTrue(i18n.save_language("en", sp))
            self.assertEqual(i18n.load_language(sp), "en")
            self.assertTrue(i18n.save_language("vi", sp))
            self.assertEqual(i18n.load_language(sp), "vi")
            # File JSON hỏng không được crash
            sp.write_text("{broken json", encoding="utf-8")
            self.assertEqual(i18n.load_language(sp), "vi")
            # Ngôn ngữ không hợp lệ tự fallback về 'vi'
            self.assertTrue(i18n.save_language("jp", sp))
            self.assertEqual(i18n.load_language(sp), "vi")

    def test_save_and_load_theme_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "settings.json"
            self.assertEqual(i18n.load_theme(sp), "light")
            self.assertTrue(i18n.save_theme("dark", sp))
            self.assertEqual(i18n.load_theme(sp), "dark")
            # Lưu theme không được làm mất language đã lưu
            self.assertTrue(i18n.save_language("en", sp))
            self.assertTrue(i18n.save_theme("light", sp))
            self.assertEqual(i18n.load_language(sp), "en")
            self.assertEqual(i18n.load_theme(sp), "light")
            # Theme không hợp lệ tự fallback về 'light'
            self.assertTrue(i18n.save_theme("neon", sp))
            self.assertEqual(i18n.load_theme(sp), "light")


if __name__ == "__main__":
    unittest.main()
