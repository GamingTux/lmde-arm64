# SPDX-License-Identifier: GPL-2.0-or-later
"""Internationalization (C libintl + Python gettext) and locale-aware number formatting."""

import gettext
import locale
import os

from __init__ import DOMAIN, LOCALE_DIR

_translator = None


def init_i18n(locale_dir=None):
    global _translator
    target_dir = locale_dir or os.environ.get("LMDE_PI_LOCALE_DIR", LOCALE_DIR)
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    try:
        locale.bindtextdomain(DOMAIN, target_dir)
        locale.textdomain(DOMAIN)
    except AttributeError:
        pass
    _translator = gettext.translation(DOMAIN, localedir=target_dir, fallback=True)
    return _translator


def _(message):
    if _translator is None:
        init_i18n()
    return _translator.gettext(message)


def ngettext(singular, plural, n):
    if _translator is None:
        init_i18n()
    return _translator.ngettext(singular, plural, n)


def fmt_float(value, decimals=1):
    try:
        return locale.format_string(f"%.{decimals}f", float(value), grouping=False)
    except Exception:
        return f"{float(value):.{decimals}f}"


def fmt_int(value):
    try:
        return locale.format_string("%d", int(value), grouping=True)
    except Exception:
        return str(int(value))
