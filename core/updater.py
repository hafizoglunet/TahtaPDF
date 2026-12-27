# -*- coding: utf-8 -*-
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Mahmut HAFIZOĞLU <https://www.hafizoglu.net>
"""
TahtaPDF - Manuel Güncelleme Kontrolü (yalnızca düğmeye basılınca, ayrı iş parçacığında çalışır).

Sorgu adresi: https://www.hafizoglu.net/versiyon/tahtapdf.json

Hem `latest_version` hem `version` anahtarlarını, `download_url` / `url` bağlantılarını
ve `note` / `changelog` özetlerini destekler. İnternet yoksa, MEB ağ filtresi / sabit portal
engeli varsa veya yanıt bozuksa kesinlikle çökmez; temiz Türkçe bilgi mesajı döndürür.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import urllib.request
from typing import Callable, Optional, Union

VERSION_JSON_URL = "https://www.hafizoglu.net/versiyon/tahtapdf.json"
VERSION_URL = VERSION_JSON_URL
DEFAULT_SITE_URL = "https://www.hafizoglu.net"
TIMEOUT_S = 4
AUTO_UPDATE_TIMEOUT_S = 3
SETTINGS_DATE_KEY = "last_update_check_date"

_SEMVER_RE = re.compile(r"^[vV]?\d+(?:\.\d+)+(?:[-+][A-Za-z0-9._-]+)?$")


def _is_valid_version_token(token: str) -> bool:
    s = (token or "").strip()
    return bool(_SEMVER_RE.match(s))


def parse_version_payload(raw_payload: Union[str, dict]) -> dict:
    """
    `tahtapdf.json` içeriğini (`str` veya `dict`) doğrular ve normalize eder:
    `{"version": "1.3.0", "url": "https://...", "note": "..."}` döndürür.
    """
    if isinstance(raw_payload, str):
        cleaned = raw_payload.lstrip("\ufeff").strip()
        if not cleaned or not cleaned.startswith("{"):
            raise ValueError("Geçerli JSON sürüm verisi bulunamadı")
        obj = json.loads(cleaned)
    elif isinstance(raw_payload, dict):
        obj = raw_payload
    else:
        raise TypeError("Desteklenmeyen sürüm verisi türü")

    if not isinstance(obj, dict):
        raise ValueError("Geçersiz JSON sürüm nesnesi")

    ver_raw = str(obj.get("latest_version") or obj.get("version") or "").strip()
    if not _is_valid_version_token(ver_raw):
        raise ValueError("Geçersiz JSON sürüm numarası")

    url = str(obj.get("download_url") or obj.get("url") or DEFAULT_SITE_URL).strip() or DEFAULT_SITE_URL
    note = str(obj.get("note") or obj.get("notes") or "").strip()
    if not note:
        changelog = obj.get("changelog")
        if isinstance(changelog, list) and changelog:
            first_item = str(changelog[0] or "").strip()
            if first_item:
                note = first_item

    return {
        "version": ver_raw.lstrip("vV"),
        "url": url,
        "note": note,
    }


def _http_get_text(url: str, timeout: int = TIMEOUT_S) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TahtaPDF-UpdateCheck",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        raw = resp.read(65536)
    return raw.decode("utf-8", errors="replace")


def fetch_json(url: str = VERSION_JSON_URL, timeout: int = TIMEOUT_S) -> dict:
    """`tahtapdf.json` adresini sorgular ve normalize sözlük döndürür."""
    raw_text = _http_get_text(url, timeout=timeout)
    return parse_version_payload(raw_text)


def _ver(v: str) -> tuple:
    out = []
    base = str(v).strip().lstrip("vV").split("-")[0].split("+")[0]
    for part in base.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits or 0))
    return tuple(out)


def check_update_details(
    current: str,
    fetch: Optional[Callable[[], Union[dict, str]]] = None,
) -> tuple[str, str, str]:
    """
    ('latest' | 'new' | 'error', Türkçe mesaj, indirme_adresi) döndürür.
    """
    try:
        payload = (fetch or fetch_json)()
        data = parse_version_payload(payload)
        latest = data["version"]
        url = data["url"]
        note = data["note"]
    except Exception:  # noqa: BLE001
        return (
            "error",
            "Güncelleme kontrol edilemedi (internet bağlantısı yok ya da erişim engelli). "
            "Çevrimdışı kullanıma güvenle devam edebilirsiniz.",
            "",
        )

    if _ver(latest) > _ver(current):
        if note:
            return "new", "Yeni sürüm var: v%s  —  %s\n%s" % (latest, url, note), url
        return "new", "Yeni sürüm var: v%s  —  %s" % (latest, url), url
    return "latest", "Sürümünüz güncel (v%s)." % current, url


def check_update(
    current: str,
    fetch: Optional[Callable[[], Union[dict, str]]] = None,
) -> tuple[str, str]:
    """('latest' | 'new' | 'error', Türkçe mesaj) döndürür."""
    status, msg, _url = check_update_details(current, fetch=fetch)
    return status, msg


def default_settings_path() -> str:
    """Kullanıcı ayar dosyası (~/.config/tahtapdf/settings.json)."""
    cfg_root = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(cfg_root, "tahtapdf", "settings.json")


def _today_iso(today: Optional[str] = None) -> str:
    if today:
        return str(today).strip()
    return datetime.date.today().isoformat()


def read_settings_json(settings_path: Optional[str] = None) -> dict:
    path = settings_path or default_settings_path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        return obj if isinstance(obj, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def write_settings_json(data: dict, settings_path: Optional[str] = None) -> bool:
    path = settings_path or default_settings_path()
    try:
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        return True
    except Exception:  # noqa: BLE001
        return False


def claim_daily_update_check(
    settings_path: Optional[str] = None,
    today: Optional[str] = None,
) -> bool:
    """
    Günde en fazla 1 kez otomatik kontrol izni verir.
    Bugün zaten kontrol edildiyse False döner; edilmediyse bugünün tarihini
    `last_update_check_date` olarak kaydedip True döner.
    """
    day = _today_iso(today)
    data = read_settings_json(settings_path)
    if str(data.get(SETTINGS_DATE_KEY) or "").strip() == day:
        return False
    data[SETTINGS_DATE_KEY] = day
    write_settings_json(data, settings_path)
    return True


def check_update_silent(
    current: str,
    fetch: Optional[Callable[[], Union[dict, str]]] = None,
    timeout: int = AUTO_UPDATE_TIMEOUT_S,
) -> Optional[dict]:
    """
    Sessiz arka plan güncelleme kontrolü.
    Yalnızca uzak sürüm yerel sürümden büyükse `{"version", "url", "note"}` döndürür;
    ağ hatası, zaman aşımı, bozuk JSON veya güncel sürüm durumunda sessizce None döndürür.
    """
    try:
        if fetch is not None:
            payload = fetch()
        else:
            payload = fetch_json(VERSION_JSON_URL, timeout=timeout)
        data = parse_version_payload(payload)
        if _ver(data["version"]) > _ver(current):
            return data
    except Exception:  # noqa: BLE001
        return None
    return None
