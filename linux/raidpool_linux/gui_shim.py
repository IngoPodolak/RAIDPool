"""Brücke zwischen Oberfläche und Programm (wie window.chrome.webview in der Windows-App)."""
import json

from . import VERSION

SHIM = """
window.rpLinux = {version: %s};
window.chrome = window.chrome || {};
window.chrome.webview = {
  postMessage: (m) => { try { window.webkit.messageHandlers.rp.postMessage(JSON.stringify(m)); } catch (e) {
    fetch('/host', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(m)}); } },
  addEventListener() {}, removeEventListener() {}
};
window.rpNativePlayer = %s;
"""


def shim(vlc_ok=False):
    return SHIM % (json.dumps(VERSION), "{vlc: true}" if vlc_ok else "null")
