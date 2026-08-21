# IDK Revenue & Purchase Analytics V3

Dashboard Streamlit untuk analisis revenue, pembelian vs penjualan, hierarchical drill-down, Pareto 80/20, exception item, monthly rank, dan monthly report.

## Perubahan V3

- Revenue ditampilkan dalam format accounting Rupiah: `Rp. 1.234.567`.
- Revenue pada metric, tabel, hover chart, sumbu revenue, dan Excel report dibuat lebih konsisten.
- Struktur project siap GitHub / Streamlit Community Cloud.
- `streamlit` dipin ke versi `1.61.1` untuk stabilitas deployment.
- `.gitignore` mencegah dataset transaksi ikut ter-commit secara tidak sengaja.

## Format import

### Penjualan
`date,month_id,nama_barang,supplier,subdept,kel_barang,sub_kel,qty,hrg_jual,subtotal`

### Pembelian
`date,month_id,nama_barang,supplier,subdept,kel_barang,sub_kel,qty,hrg_beli,subtotal`

## Jalankan lokal Windows

1. Jalankan `install.bat` sekali untuk instal dependency.
2. Jalankan `run_dashboard.bat`.
3. Dashboard terbuka di `http://localhost:8501`.

## Deploy Cloud

Baca `DEPLOY_GITHUB_STREAMLIT.md` untuk langkah lengkap GitHub + Streamlit Community Cloud.

## Catatan data

Untuk repository public, jangan commit CSV transaksi bisnis. Upload data melalui sidebar aplikasi.
