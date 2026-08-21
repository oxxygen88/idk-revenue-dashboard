# Deploy IDK Revenue Dashboard ke GitHub + Streamlit Community Cloud

## Struktur repository yang direkomendasikan

Pastikan file berikut berada langsung di root repository:

```text
app.py
requirements.txt
README.md
.gitignore
.streamlit/config.toml
template_penjualan.csv
template_pembelian.csv
```

File `install.bat` dan `run_dashboard.bat` boleh tetap ada untuk pemakaian lokal Windows.

**Jangan upload dataset transaksi ke repository public.** Aplikasi sudah menyediakan file uploader CSV.

---

## A. Buat repository GitHub

1. Login ke GitHub.
2. Klik **New repository**.
3. Contoh nama repository: `idk-revenue-dashboard`.
4. Pilih **Private** jika data/source hanya untuk internal, atau Public bila memang ingin terbuka.
5. Klik **Create repository**.

---

## B. Upload menggunakan Git dari Windows

Buka PowerShell di folder aplikasi lalu jalankan:

```powershell
git init
git branch -M main
git add .
git commit -m "Initial IDK revenue dashboard"
git remote add origin https://github.com/USERNAME/idk-revenue-dashboard.git
git push -u origin main
```

Ganti `USERNAME` dengan username GitHub Anda.

Jika repository sudah pernah dihubungkan ke origin, jangan jalankan `git remote add origin` lagi.

### Update aplikasi berikutnya

```powershell
git add .
git commit -m "Update dashboard"
git push
```

Streamlit Community Cloud akan membaca commit baru dan memperbarui aplikasi.

---

## C. Alternatif tanpa Git command

1. Buka repository GitHub.
2. Klik **Add file → Upload files**.
3. Drag semua isi folder aplikasi ke halaman GitHub.
4. Pastikan `app.py` dan `requirements.txt` berada di root repository.
5. Commit changes.

Catatan: folder/file yang diawali titik seperti `.streamlit` dan `.gitignore` kadang lebih nyaman di-upload menggunakan Git command atau GitHub Desktop.

---

## D. Deploy ke Streamlit Community Cloud

1. Buka `https://share.streamlit.io`.
2. Login dengan GitHub.
3. Hubungkan/authorize repository GitHub bila diminta.
4. Klik **Create app**.
5. Pilih **Yup, I have an app**.
6. Isi:
   - Repository: `USERNAME/idk-revenue-dashboard`
   - Branch: `main`
   - Main file path: `app.py`
7. Optional: isi App URL sesuai nama yang diinginkan.
8. Pada Advanced settings, gunakan Python 3.11 bila tersedia agar sama dengan environment lokal.
9. Klik **Deploy**.

Setelah build selesai, aplikasi akan memiliki URL seperti:

```text
https://nama-app.streamlit.app
```

---

## E. Pemakaian data di Cloud

Dataset tidak perlu berada di GitHub. Setelah aplikasi terbuka:

1. Upload CSV Penjualan dari sidebar.
2. Upload CSV Pembelian dari sidebar.
3. Dashboard akan memproses file untuk session tersebut.

Upload melalui Streamlit Community Cloud bersifat runtime/session, bukan database permanen. Jika nanti data harus tersimpan otomatis dan dipakai bersama banyak user, gunakan database/object storage terpisah.

---

## F. Troubleshooting build

### ModuleNotFoundError
Pastikan library ada di `requirements.txt`.

### App file not found
Pastikan Main file path adalah `app.py` dan file berada di root repo.

### Repository tidak muncul di Streamlit
Pastikan GitHub sudah di-authorize dan akun memiliki akses/admin ke repository.

### Perubahan kode belum terlihat
Push commit ke branch yang dipakai aplikasi (`main`). Streamlit akan membaca perubahan repository dan melakukan update/redeploy.
