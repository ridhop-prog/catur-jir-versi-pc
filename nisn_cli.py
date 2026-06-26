
import re
import time
import logging
from pathlib import Path

import click
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# Import the shared Chrome builder
from utils.chrome import build_driver

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")

URL = "https://nisn.data.kemendikdasmen.go.id/"

def extract_nisn_data(page_source: str) -> dict:
    """Parse the HTML source and extract relevant fields.
    The site displays data in a simple table/definition list. We use regexes to pull out
    the most common labels: NISN, Nama, Tempat/Tanggal Lahir, Nama Ibu, Status.
    Returns a dict with those keys (or empty strings if not found)."""
    patterns = {
        "nisn": r"NISN\s*[:\-]?\s*([0-9]{10,})",
        "nama": r"Nama\s*[:\-]?\s*([^<\n]+)",
        "ttl": r"Tempat/Tanggal Lahir\s*[:\-]?\s*([^<\n]+)",
        "ibu": r"Nama Ibu\s*[:\-]?\s*([^<\n]+)",
        "status": r"Status\s*[:\-]?\s*([^<\n]+)",
    }
    data = {}
    for key, pat in patterns.items():
        m = re.search(pat, page_source, re.IGNORECASE)
        data[key] = m.group(1).strip() if m else "-"
    return data

def print_ascii_card(data: dict):
    """Print a bordered ASCII card with the extracted data."""
    lines = [
        f"NISN          : {data.get('nisn', '-')}",
        f"Nama          : {data.get('nama', '-')}",
        f"TTL           : {data.get('ttl', '-')}",
        f"Nama Ibu      : {data.get('ibu', '-')}",
        f"Status        : {data.get('status', '-')}",
    ]
    width = max(len(line) for line in lines) + 2
    border = "+" + "-" * width + "+"
    print(border)
    for line in lines:
        print(f"| {line.ljust(width - 1)}|")
    print(border)

@click.command()
@click.option("--nisn", required=True, help="Nomor NISN yang ingin dicari (10 digit atau lebih).")
def main(nisn: str):
    """Cari data siswa berdasarkan NISN menggunakan Selenium.
    Bot akan membuka browser, mengisi NISN, menunggu Anda menyelesaikan CAPTCHA secara manual,
    lalu mengekstrak dan menampilkan hasil di terminal.
    """
    logging.info("Mempersiapkan driver Chrome …")
    driver = build_driver()
    try:
        driver.get(URL)
        logging.info(f"Membuka {URL}")
        # Tunggu input NISN muncul
        wait = WebDriverWait(driver, 20)
        nisn_input = wait.until(
            EC.presence_of_element_located(
                (By.XPATH, "//input[contains(@name, 'nisn') or contains(@placeholder, 'NISN')]")
            )
        )
        nisn_input.clear()
        nisn_input.send_keys(nisn)
        logging.info("NISN dimasukkan, silakan selesaikan CAPTCHA di jendela browser.")
        click.confirm = lambda *args, **kwargs: None  # suppress click's confirm prompt
        input("→ Setelah menyelesaikan CAPTCHA, tekan <Enter> di terminal untuk melanjutkan …")

        # Cari tombol "Cari" atau yang mengandung teks Cari/Submit
        try:
            search_btn = driver.find_element(By.XPATH, "//button[contains(translate(., 'CARI', 'cari'), 'cari')]")
        except Exception:
            # fallback: first button of type submit
            try:
                search_btn = driver.find_element(By.XPATH, "//button[@type='submit']")
            except Exception:
                search_btn = None
        if search_btn:
            search_btn.click()
            logging.info("Tombol Cari diklik, menunggu hasil …")
        else:
            logging.warning("Tidak menemukan tombol Cari – melanjutkan tanpa klik.")

        # Tunggu hasil muncul – biasanya ada elemen yang mengandung teks NISN
        try:
            wait.until(EC.presence_of_element_located((By.XPATH, "//*[contains(text(), 'NISN') or contains(text(), 'Nama')]))
        except Exception:
            logging.warning("Waktu tunggu hasil habis – tetap mencoba ekstraksi.")

        page = driver.page_source
        data = extract_nisn_data(page)
        print_ascii_card(data)
    finally:
        driver.quit()
        logging.info("Browser ditutup.")

if __name__ == "__main__":
    main()
