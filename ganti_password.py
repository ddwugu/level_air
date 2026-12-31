"""Jalankan: python ganti_password.py  -> menulis hash baru ke .streamlit/secrets.toml"""
import getpass, hashlib, os
from pathlib import Path
u = input("User: "); p = getpass.getpass("Password baru: "); s = os.urandom(16).hex()
h = hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(s), 300000).hex()
Path(".streamlit/secrets.toml").write_text(f'[login]\nuser = "{u}"\nsalt = "{s}"\nhash = "{h}"\n'); print("Tersimpan.")
