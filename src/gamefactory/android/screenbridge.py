"""Wi-Fi ADB for a physical phone, following ScreenBridge.

https://github.com/wmndilshan/ScreenBridge — the control server switches a USB
session to `adb tcpip` and then `adb connect`. ScreenBridge prefers the first
private `src` address. Phones that also have LTE list that address first, so
this picker prefers the address that shares a /24 with this computer.
"""

from __future__ import annotations

import re
import socket
import subprocess
import time
from typing import Dict, List, Optional

from gamefactory.android.device import DeviceError, device_states
from gamefactory.core.toolchain import find_adb

_IPV4 = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
_WIFI_SHELL = "ip -4 route; echo ---; ip -4 addr; echo ---; getprop dhcp.wlan0.ipaddress"


def is_usable_ipv4(value: str) -> bool:
    if not isinstance(value, str) or not _IPV4.match(value):
        return False
    parts = [int(part) for part in value.split(".")]
    if any(part > 255 for part in parts):
        return False
    if value in ("0.0.0.0", "255.255.255.255"):
        return False
    if value.startswith(("127.", "169.254.", "0.")):
        return False
    return True


def is_private_ipv4(value: str) -> bool:
    if not is_usable_ipv4(value):
        return False
    a, b = (int(part) for part in value.split(".")[:2])
    if a == 10:
        return True
    if a == 192 and b == 168:
        return True
    if a == 172 and 16 <= b <= 31:
        return True
    return False


def is_wireless_serial(serial: str) -> bool:
    if not isinstance(serial, str) or ":" not in serial:
        return False
    host, _, port = serial.rpartition(":")
    if not is_usable_ipv4(host) or not port.isdigit():
        return False
    number = int(port)
    return 1 <= number <= 65535 and str(number) == port


def same_lan(phone: str, pc_addresses: List[str]) -> bool:
    if not is_usable_ipv4(phone):
        return False
    prefix = ".".join(phone.split(".")[:3]) + "."
    return any(is_usable_ipv4(address) and address.startswith(prefix) for address in pc_addresses)


def lan_ipv4() -> List[str]:
    addresses: List[str] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except socket.gaierror:
        infos = []
    for info in infos:
        address = info[4][0]
        if is_usable_ipv4(address) and not address.startswith("127.") and address not in addresses:
            addresses.append(address)
    # Hostname lookup misses some interfaces; ask the kernel for the rest.
    try:
        output = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        output = ""
    for match in re.finditer(r"\binet\s+(\d{1,3}(?:\.\d{1,3}){3})/", output):
        address = match.group(1)
        if is_usable_ipv4(address) and address not in addresses:
            addresses.append(address)
    return addresses


def parse_wifi_addresses(output: str, pc_addresses: Optional[List[str]] = None) -> Dict[str, object]:
    """Pull candidate phone addresses out of `ip` / `getprop` output."""
    src: List[str] = []
    inet: List[str] = []
    wlan: List[str] = []
    bare: List[str] = []
    current_iface = ""
    for line in str(output or "").splitlines():
        iface = re.search(r"^\d+:\s+(\S+):", line)
        if iface:
            current_iface = iface.group(1)
        src_match = re.search(r"\bsrc\s+(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        if src_match and is_usable_ipv4(src_match.group(1)):
            src.append(src_match.group(1))
            if "wlan" in line or current_iface.startswith("wlan"):
                wlan.append(src_match.group(1))
        for match in re.finditer(r"\binet\s+(\d{1,3}(?:\.\d{1,3}){3})\b", line):
            if is_usable_ipv4(match.group(1)):
                inet.append(match.group(1))
                if current_iface.startswith("wlan"):
                    wlan.append(match.group(1))
        trimmed = line.strip()
        if is_usable_ipv4(trimmed):
            bare.append(trimmed)
    addresses = list(dict.fromkeys([*wlan, *src, *inet, *bare]))
    pcs = pc_addresses if pc_addresses is not None else lan_ipv4()
    preferred = next((address for address in addresses if same_lan(address, pcs)), None)
    if preferred is None:
        preferred = next((address for address in addresses if is_private_ipv4(address)), None)
    if preferred is None and addresses:
        preferred = addresses[0]
    return {"preferred": preferred, "addresses": addresses, "wlan": list(dict.fromkeys(wlan))}


def parse_mdns(output: str) -> List[Dict[str, object]]:
    services = []
    for line in str(output or "").splitlines():
        parts = line.strip().split()
        if len(parts) < 3:
            continue
        endpoint, type_name = parts[-1], parts[-2]
        match = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})$", endpoint)
        if not match or not type_name.startswith("_adb") or not is_usable_ipv4(match.group(1)):
            continue
        port = int(match.group(2))
        if port < 1 or port > 65535:
            continue
        if "pairing" in type_name:
            kind = "pairing"
        elif "tls-connect" in type_name or type_name == "_adb._tcp":
            kind = "connect"
        else:
            kind = "adb"
        services.append({"name": " ".join(parts[:-2]), "type": type_name, "host": match.group(1), "port": port, "kind": kind})
    return services


def _adb(*args: str, timeout: int = 20) -> subprocess.CompletedProcess:
    binary = find_adb()
    if not binary:
        raise DeviceError("adb binary not found")
    return subprocess.run([binary, *args], capture_output=True, text=True, timeout=timeout)


def read_phone_addresses(serial: str) -> Dict[str, object]:
    result = _adb("-s", serial, "shell", _WIFI_SHELL, timeout=8)
    parsed = parse_wifi_addresses((result.stdout or "") + "\n" + (result.stderr or ""))
    if not parsed["preferred"] and result.returncode != 0:
        raise DeviceError((result.stderr or result.stdout or "could not read the phone address").strip()[-300:])
    return parsed


def _usb_serial(preferred: Optional[str]) -> str:
    ready = [
        serial
        for serial, state in device_states().items()
        if state == "device" and not is_wireless_serial(serial) and not serial.startswith("emulator-")
    ]
    if preferred and preferred in ready:
        return preferred
    if len(ready) == 1:
        return ready[0]
    if not ready:
        raise DeviceError("Plug the phone in over USB once and accept the debugging prompt, then switch to Wi-Fi.")
    raise DeviceError(f"multiple USB phones connected {ready}; pass an explicit serial")


def connect_wireless(host: str, port: int = 5555) -> Dict[str, object]:
    if not is_usable_ipv4(host):
        raise DeviceError("Enter a phone IP address such as 192.168.1.40")
    if not 1 <= int(port) <= 65535:
        raise DeviceError("Invalid port.")
    target = f"{host}:{int(port)}"
    last = ""
    for _ in range(4):
        result = _adb("connect", target, timeout=8)
        last = f"{result.stdout} {result.stderr}".strip()
        if result.returncode == 0 and not re.search(r"failed|cannot|unable", last, re.I):
            break
        time.sleep(0.7)
    else:
        raise DeviceError(last or "adb connect failed.")
    state = ""
    for _ in range(8):
        state = device_states().get(target, "")
        if state == "device":
            warning = None
            if not same_lan(host, lan_ipv4()):
                warning = "The phone IP is not on the same /24 as this PC. Join both to the same Wi-Fi."
            return {"ok": True, "serial": target, "host": host, "port": int(port), "transport": "wifi", "warning": warning}
        time.sleep(0.5)
    if state == "unauthorized":
        raise DeviceError(f"{target} is waiting for you. On the phone, tap Allow on the USB/wireless debugging prompt, then press Wi-Fi again.")
    raise DeviceError(f"adb reported a connection to {target}, but the device is {state or 'not ready'}. Keep the phone unlocked on the same Wi-Fi.")


def switch_usb_to_wifi(serial: Optional[str] = None, port: int = 5555) -> Dict[str, object]:
    """Enable TCP debugging on the USB phone and connect to its Wi-Fi address."""
    if not 1 <= int(port) <= 65535:
        raise DeviceError("Invalid port.")
    usb = _usb_serial(serial)
    parsed = read_phone_addresses(usb)
    host = parsed.get("preferred")
    if not host:
        raise DeviceError("The phone has no Wi-Fi address. Join it to the same network as this PC, then try again.")
    enabled = _adb("-s", usb, "tcpip", str(int(port)), timeout=12)
    if enabled.returncode != 0:
        detail = (enabled.stderr or enabled.stdout or "adb tcpip failed").strip()
        raise DeviceError(detail[-300:])
    time.sleep(1.5)
    result = connect_wireless(str(host), int(port))
    result["usb"] = usb
    result["addresses"] = parsed["addresses"]
    return result
