ACTIONS = {
    "High Value": "Pertahankan dengan akses awal produk dan layanan prioritas.",
    "Loyal": "Tawarkan poin loyalitas atau produk pelengkap.",
    "Occasional": "Dorong pembelian berikutnya dengan rekomendasi produk relevan.",
    "At-Risk": "Kirim penawaran reaktivasi dan tanyakan alasan berhenti berbelanja.",
}


def recommend(segment, level):
    if level in ("Sangat Rendah", "Rendah") and segment != "At-Risk":
        return "Hubungi pelanggan kembali dan tawarkan insentif untuk transaksi berikutnya."
    return ACTIONS.get(segment, "Sesuaikan penawaran dengan frekuensi dan nilai pembelian.")
