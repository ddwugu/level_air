# Puspa Flood Watch (PPS-15)

    pip install -r requirements.txt
    streamlit run app.py

- Saat pertama dibuka dengan internet, app mengunduh arsip debit sejak 1984. Setelah itu tab 12 bulan memakai arsip penuh.
- Batas banjir: `BATAS` di `engine.py`.
- Ganti password: `python ganti_password.py`. Jangan unggah `.streamlit/secrets.toml` ke GitHub. Di Streamlit Cloud, salin isinya ke menu Secrets.
- Di Streamlit Cloud, file bisa kembali ke versi repo saat app restart, jadi input level tidak tersimpan permanen. Pakai server sendiri kalau perlu riwayat.
- Sumber debit: Open-Meteo Flood API (GloFAS). Cek lisensi untuk pemakaian perusahaan.
