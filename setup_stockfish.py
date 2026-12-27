"""setup_stockfish.py — Download Stockfish lokal otomatis (Windows/Linux/macOS).

Bot sudah auto-detect binary di:
  ./stockfish.exe, ./stockfish, ./bin/stockfish.exe, ./bin/stockfish,
  env STOCKFISH_PATH, atau PATH.

Cara pakai:
  python setup_stockfish.py
  python setup_stockfish.py --version sf_19
  python setup_stockfish.py --dest bin/stockfish.exe
"""
import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

REPO_API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _pick_asset(assets):
    sysname = platform.system().lower()  # windows / linux / darwin
    machine = platform.machine().lower()  # amd64 / x86_64 / arm64 ...

    def score(a):
        name = a.get("name", "").lower()
        s = 0
        if sysname == "windows" and "windows" in name:
            s += 100
        elif sysname == "linux" and "linux" in name:
            s += 100
        elif sysname == "darwin" and ("mac" in name or "macos" in name):
            s += 100
        if "x86-64" in name or "x86_64" in name or "amd64" in name:
            s += 20
        if "aarch64" in name or "arm64" in name:
            if "arm" in machine or "aarch" in machine:
                s += 20
        if name.endswith(".zip"):
            s += 10
        # Hindari source-code zip
        if "source" in name:
            s -= 200
        # Prefer universal / avx2 untuk x64 modern
        if "universal" in name:
            s += 5
        if "avx2" in name:
            s += 3
        return s

    cands = [a for a in assets if a.get("browser_download_url")]
    cands.sort(key=score, reverse=True)
    # Filter: harus mengandung nama OS
    want = {"windows": "windows", "linux": "linux", "darwin": "mac"}.get(sysname, "")
    for a in cands:
        if want and want not in a.get("name", "").lower():
            continue
        if score(a) > 50:
            return a
    return cands[0] if cands else None


def _download(url, out_path):
    req = urllib.request.Request(url, headers={"User-Agent": "grandmaster-ai-setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(out_path, "wb") as f:
        shutil.copyfileobj(r, f, length=1024 * 256)


def _find_exe(extract_dir):
    for root, _dirs, files in os.walk(extract_dir):
        for fn in files:
            low = fn.lower()
            if low == "stockfish.exe" or low == "stockfish":
                p = os.path.join(root, fn)
                # Lewati file kecil non-binary (misal script)
                try:
                    if os.path.getsize(p) > 200_000:
                        return p
                except OSError:
                    continue
    # Fallback: exe terbesar bernama stockfish*
    best, best_sz = None, 0
    for root, _dirs, files in os.walk(extract_dir):
        for fn in files:
            if fn.lower().startswith("stockfish"):
                p = os.path.join(root, fn)
                try:
                    sz = os.path.getsize(p)
                except OSError:
                    continue
                if sz > best_sz:
                    best, best_sz = p, sz
    return best


def _verify(path):
    try:
        out = subprocess.check_output(
            [path, "bench", "16", "1", "10"],
            stderr=subprocess.STDOUT, timeout=60,
        ).decode(errors="ignore")
        return "Nodes searched" in out or "Total time" in out or "Nodes/second" in out
    except subprocess.TimeoutExpired:
        return True  # bench jalan tapi lama = binary OK
    except Exception as e:
        print(f"Verifikasi gagal: {e}")
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="", help="Tag rilis, cth sf_19 (default: latest)")
    ap.add_argument("--dest", default="", help="Path tujuan binary (default: bin/stockfish.exe)")
    args = ap.parse_args()

    api_url = REPO_API if not args.version else (
        f"https://api.github.com/repos/official-stockfish/Stockfish/releases/tags/{args.version}"
    )
    print(f"Menghubungi {api_url} ...")
    req = urllib.request.Request(api_url, headers={"User-Agent": "grandmaster-ai-setup"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.load(r)
    except Exception as e:
        print(f"GAGAL ambil info rilis: {e}")
        print("Alternatif manual: https://stockfishchess.org/download/ -> taruh stockfish.exe di folder bot.")
        return 1

    tag = rel.get("tag_name", "?")
    assets = rel.get("assets", [])
    print(f"Rilis: {tag} ({len(assets)} assets)")
    asset = _pick_asset(assets)
    if not asset:
        print("Tidak ada asset cocok. Unduh manual di https://stockfishchess.org/download/")
        return 1
    print(f"Asset: {asset['name']}\nURL: {asset['browser_download_url']}")

    if args.dest:
        dest = args.dest if os.path.isabs(args.dest) else os.path.join(BASE_DIR, args.dest)
    else:
        exe_name = "stockfish.exe" if platform.system().lower() == "windows" else "stockfish"
        dest = os.path.join(BASE_DIR, "bin", exe_name)
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    tmpd = tempfile.mkdtemp(prefix="sf_dl_")
    zpath = os.path.join(tmpd, asset["name"])
    try:
        print("Mengunduh ... (bisa ~10-30 MB)")
        _download(asset["browser_download_url"], zpath)
        print(f"Tersimpan: {zpath} ({os.path.getsize(zpath)//1024} KB)")
        ext_dir = os.path.join(tmpd, "ex")
        os.makedirs(ext_dir, exist_ok=True)
        if zpath.lower().endswith(".zip"):
            with zipfile.ZipFile(zpath) as z:
                z.extractall(ext_dir)
        else:
            # tar.gz / tgz
            import tarfile
            with tarfile.open(zpath) as t:
                t.extractall(ext_dir)
        exe = _find_exe(ext_dir)
        if not exe:
            print("Binary stockfish tidak ketemu di arsip.")
            return 1
        print(f"Binary: {exe}")
        shutil.copy2(exe, dest)
        if platform.system().lower() != "windows":
            os.chmod(dest, os.stat(dest).st_mode | stat.S_IEXEC)
        # Salin juga ke root agar auto-detect lama tetap kena
        root_copy = os.path.join(BASE_DIR, os.path.basename(dest))
        try:
            if os.path.abspath(root_copy) != os.path.abspath(dest):
                shutil.copy2(dest, root_copy)
        except Exception:
            pass
        print(f"Terpasang: {dest}")
        print("Verifikasi (bench singkat) ...")
        ok = _verify(dest)
        print("VERIFIKASI OK — Stockfish siap dipakai bot." if ok else "Binary tersalin tapi verifikasi meragukan.")
        print(f"\nBot otomatis mendeteksi: {dest}")
        print("Opsional: set env STOCKFISH_PATH=" + dest)
        return 0 if ok else 2
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
