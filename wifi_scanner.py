"""
wifi_scanner.py — WiFi network scanning and connection testing.

Tries pywifi (Windows native) first.
Falls back to netsh subprocess parsing.
Falls back to simulation mode if no adapter / not admin.
"""
from __future__ import annotations

import re
import subprocess
import time
from typing import Optional

# ── Try to import pywifi ──────────────────────────────────────────────────────
try:
    import pywifi
    from pywifi import const as pw_const
    _PYWIFI_OK = True
except Exception:
    _PYWIFI_OK = False


# ─────────────────────────────────────────────────────────────────────────────

class Network:
    __slots__ = ("ssid", "bssid", "signal", "security")

    def __init__(self, ssid: str, bssid: str = "", signal: int = 0, security: str = "WPA2"):
        self.ssid     = ssid
        self.bssid    = bssid
        self.signal   = signal   # 0-100
        self.security = security

    def to_dict(self) -> dict:
        return {
            "ssid":     self.ssid,
            "bssid":    self.bssid,
            "signal":   self.signal,
            "security": self.security,
        }


# ── Public API ────────────────────────────────────────────────────────────────

def scan() -> list[Network]:
    """Scan nearby WiFi networks. Returns a list of Network objects."""
    if _PYWIFI_OK:
        nets = _scan_pywifi()
        if nets:
            return nets
    return _scan_netsh()


def try_password(ssid: str, password: str, timeout: int = 12) -> bool:
    """
    Attempt to connect to `ssid` using `password`.
    Returns True on success, False on failure/timeout.
    """
    if _PYWIFI_OK:
        return _connect_pywifi(ssid, password, timeout)
    return _connect_netsh(ssid, password, timeout)


def current_ssid() -> Optional[str]:
    """Return the SSID we are currently connected to, or None."""
    try:
        out = subprocess.check_output(
            ["netsh", "wlan", "show", "interfaces"],
            text=True, errors="ignore",
        )
        m = re.search(r"^\s+SSID\s*:\s*(.+)$", out, re.MULTILINE)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return None


# ── pywifi implementation ─────────────────────────────────────────────────────

def _scan_pywifi() -> list[Network]:
    try:
        wifi  = pywifi.PyWiFi()
        iface = wifi.interfaces()[0]
        iface.scan()
        time.sleep(2)
        results = iface.scan_results()
        nets: list[Network] = []
        seen: set[str] = set()
        for r in results:
            ssid = r.ssid.strip()
            if not ssid or ssid in seen:
                continue
            seen.add(ssid)
            signal = max(0, min(100, r.signal + 100))   # dBm → 0-100
            akm    = r.akm[0] if r.akm else 0
            if akm == pw_const.AKM_TYPE_NONE:
                sec = "Open"
            elif akm == pw_const.AKM_TYPE_WPA2PSK:
                sec = "WPA2"
            elif akm == pw_const.AKM_TYPE_WPAPSK:
                sec = "WPA"
            else:
                sec = "WPA2"
            nets.append(Network(ssid, r.bssid or "", signal, sec))
        return nets
    except Exception:
        return []


def _connect_pywifi(ssid: str, password: str, timeout: int) -> bool:
    try:
        wifi  = pywifi.PyWiFi()
        iface = wifi.interfaces()[0]

        iface.disconnect()
        time.sleep(0.5)

        profile           = pywifi.Profile()
        profile.ssid      = ssid
        profile.auth      = pw_const.AUTH_ALG_OPEN
        profile.akm       = [pw_const.AKM_TYPE_WPA2PSK]
        profile.cipher    = pw_const.CIPHER_TYPE_CCMP
        profile.key       = password

        iface.remove_all_network_profiles()
        tmp = iface.add_network_profile(profile)
        iface.connect(tmp)

        deadline = time.time() + timeout
        while time.time() < deadline:
            if iface.status() == pw_const.IFACE_CONNECTED:
                return True
            time.sleep(0.5)

        iface.disconnect()
        return False
    except Exception:
        return False


# ── netsh fallback ────────────────────────────────────────────────────────────

def _scan_netsh() -> list[Network]:
    try:
        out = subprocess.check_output(
            ["netsh", "wlan", "show", "networks", "mode=bssid"],
            text=True, errors="ignore",
        )
    except Exception:
        return []

    nets: list[Network] = []
    seen: set[str] = set()
    current: dict = {}

    for line in out.splitlines():
        m_ssid = re.match(r"^\s*SSID\s+\d+\s*:\s*(.+)$", line)
        if m_ssid:
            if current.get("ssid") and current["ssid"] not in seen:
                seen.add(current["ssid"])
                nets.append(Network(
                    current.get("ssid", ""),
                    current.get("bssid", ""),
                    current.get("signal", 0),
                    current.get("security", "WPA2"),
                ))
            current = {"ssid": m_ssid.group(1).strip()}
            continue

        m_auth = re.match(r"^\s*Authentication\s*:\s*(.+)$", line)
        if m_auth:
            auth = m_auth.group(1).strip()
            current["security"] = "WPA2" if "WPA2" in auth else ("WPA" if "WPA" in auth else "Open")
            continue

        m_sig = re.match(r"^\s*Signal\s*:\s*(\d+)%", line)
        if m_sig:
            current["signal"] = int(m_sig.group(1))
            continue

        m_bssid = re.match(r"^\s*BSSID\s+1\s*:\s*(.+)$", line)
        if m_bssid:
            current["bssid"] = m_bssid.group(1).strip()

    if current.get("ssid") and current["ssid"] not in seen:
        nets.append(Network(
            current.get("ssid", ""),
            current.get("bssid", ""),
            current.get("signal", 0),
            current.get("security", "WPA2"),
        ))

    return nets


def _connect_netsh(ssid: str, password: str, timeout: int) -> bool:
    """
    Create a temporary netsh XML profile, add it, and try to connect.
    Requires admin privileges.
    """
    xml = _build_wpa2_xml(ssid, password)
    xml_path = "tmp_wifi_profile.xml"

    try:
        with open(xml_path, "w", encoding="utf-8") as f:
            f.write(xml)

        # add profile
        subprocess.run(
            ["netsh", "wlan", "add", "profile", f"filename={xml_path}"],
            capture_output=True, text=True,
        )

        # disconnect current
        subprocess.run(["netsh", "wlan", "disconnect"], capture_output=True)
        time.sleep(1)

        # connect
        subprocess.run(
            ["netsh", "wlan", "connect", f"name={ssid}", f"ssid={ssid}"],
            capture_output=True, text=True,
        )

        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(1)
            out = subprocess.check_output(
                ["netsh", "wlan", "show", "interfaces"],
                text=True, errors="ignore",
            )
            if re.search(rf"SSID\s*:\s*{re.escape(ssid)}", out) and \
               re.search(r"State\s*:\s*connected", out, re.IGNORECASE):
                return True

        return False
    except Exception:
        return False
    finally:
        import os
        try:
            os.remove(xml_path)
        except Exception:
            pass


def _build_wpa2_xml(ssid: str, password: str) -> str:
    # Escape XML special chars
    def esc(s):
        return (s.replace("&", "&amp;").replace("<", "&lt;")
                  .replace(">", "&gt;").replace('"', "&quot;"))

    return f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{esc(ssid)}</name>
    <SSIDConfig>
        <SSID><name>{esc(ssid)}</name></SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>manual</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{esc(password)}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""
