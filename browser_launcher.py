#!/usr/bin/env python3
"""Spolecny vyber prohlizece pro Windows portable i systemovy launcher."""
import glob
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_URL = "http://127.0.0.1:5000/"
STARTUP_TIMEOUT = 60


def wait_for_server():
    deadline = time.monotonic() + STARTUP_TIMEOUT
    print("Cekam, az MojeAI zacne odpovidat...", flush=True)
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(APP_URL, timeout=2) as response:
                if response.status < 500:
                    return True
        except urllib.error.HTTPError as error:
            if error.code < 500:
                return True
            print(f"[CHYBA] Server odpovida chybou HTTP {error.code}.")
            return False
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(0.5)
    print(f"[CHYBA] Server nezacal odpovidat do {STARTUP_TIMEOUT} sekund.")
    return False


def find_portable_browsers():
    # Zachovava puvodni konvenci: spustitelne soubory v podslozkach www/.
    pattern = os.path.join(BASE_DIR, "www", "*", "*.exe")
    return sorted(set(glob.glob(pattern)), key=lambda path: os.path.basename(path).lower())


def main():
    if "--wait" in sys.argv and not wait_for_server():
        input("Server neni pripraven. Stiskni Enter pro ukonceni...")
        return 1

    browsers = find_portable_browsers()
    print("\n" + "=" * 60)
    print("   VYBER PROHLIZECE")
    print("=" * 60)

    for index, path in enumerate(browsers, 1):
        print(f"   {index}. {os.path.basename(path)}")

    system_choice = len(browsers) + 1
    manual_choice = system_choice + 1
    print(f"   {system_choice}. Systemovy prohlizec")
    print(f"   {manual_choice}. Otevru si sam")

    raw = input("\nZadej cislo (Enter = prvni): ").strip()
    try:
        choice = int(raw) if raw else 1
    except ValueError:
        choice = 1
    if not 1 <= choice <= manual_choice:
        print("[VAROVANI] Neplatna volba, pouziji prvni moznost.")
        choice = 1

    if choice <= len(browsers):
        browser = browsers[choice - 1]
        print(f"Spoustim: {os.path.basename(browser)}")
        subprocess.Popen([browser, APP_URL], cwd=os.path.dirname(browser))
    elif choice == system_choice:
        print("Oteviram systemovy prohlizec...")
        webbrowser.open(APP_URL)
    else:
        print(f"Otevri adresu: {APP_URL}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
