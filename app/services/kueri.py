"""Kueri pustaka yang tetap dan deterministik, dipilih dari data kondisi."""

import colorsys
import re

from app.models.condition import Condition

_BATAS = {"ph": (3, 10), "humidity": (0, 100), "temperature": (5, 55)}

_G = {"gejala_defisiensi", "keracunan_hara", "bwd", "phsl", "pedoman_resmi"}
_P = {"gejala_defisiensi", "pedoman_resmi"}
_A = {"air_irigasi", "air_dan_iklim", "pedoman_resmi", "fase_pertumbuhan"}
_TEPI = r"(tepi|pinggir|ujung)[\w ]{0,20}(coklat|cokelat|kering|mengering|gosong|terbakar)"

# (nama, pola, kueri, kategori); urutan = prioritas
_TOPIK = (
    ("asem", r"\basem|akar[\w ]{0,15}(coklat|cokelat|hitam|busuk)|bau (busuk|telur)",
     "asem-aseman akar coklat busuk jerami belum melapuk drainase keracunan",
     {"keracunan_hara", "lahan_khusus"}),
    ("karat", r"karat|kemerahan|bronzing|jingga",
     "keracunan besi bercak coklat kemerahan seperti karat daun padi kahat seng iron toxicity bronzing",
     {"gejala_defisiensi", "keracunan_hara", "phsl"}),
    ("tepi_kalium", _TEPI,
     "kahat kalium gejala ujung tepi daun tua coklat seperti terbakar", _G),
    ("tepi_hawar", _TEPI, "hawar daun bakteri kresek gejala tepi daun mengering", _P),
    ("bercak", r"bercak[\w ]{0,12}(coklat|cokelat|belah)|\bblas\b|belah ketupat",
     "bercak coklat belah ketupat pada daun penyakit blas bercak coklat pengendalian", _P),
    ("daun_tua", r"\b(tua|bawah)(nya)?\b[\w ]{0,15}(kuning|menguning)",
     "kekurangan nitrogen daun tua menguning tanaman kerdil anakan sedikit gejala", _G),
    ("daun_muda", r"\b(muda|pucuk)(nya)?\b[\w ]{0,15}(kuning|menguning)",
     "daun muda menguning kahat belerang sulfur seng gejala", _G),
    ("hama", r"wereng|keong|tikus|penggerek|sundep|beluk|walang|tungro|kresek",
     "{match} hama penyakit padi gejala pengendalian terpadu", _P),
    ("salin", r"\basin|keasinan|\bpayau|\bsalin|air laut|dekat laut",
     "padi sawah salin air asin gejala keracunan garam pencucian drainase varietas toleran",
     {"lahan_khusus", "salinitas_ec"}),
    ("rendam", r"banjir|terendam",
     "padi terendam banjir varietas toleran rendaman penanganan setelah banjir",
     {"air_irigasi", "pedoman_resmi", "varietas"}),
    ("rebah", r"rebah", "tanaman padi rebah penyebab pemupukan nitrogen berlebihan pengairan",
     {"pedoman_resmi", "pemupukan"}),
    ("jerami", r"jerami", "jerami jangan dibakar dikembalikan ke sawah kalium hilang",
     {"pedoman_resmi", "pemupukan", "pupuk_organik"}),
)

_MENDESAK = {"asem", "karat", "tepi_hawar", "bercak", "hama", "kering", "panas"}

_FASE = {
    "vegetatif": ("pemupukan susulan urea Bagan Warna Daun BWD anakan aktif umur HST",
                  {"bwd", "pemupukan", "pedoman_resmi", "phsl"}),
    "generatif": ("pupuk susulan primordia bunting waktu pemberian urea terakhir",
                  {"bwd", "pemupukan", "pedoman_resmi"}),
    "pemasakan": ("pengeringan sawah sebelum panen fase pemasakan drain the field before harvest", _A),
}


def invalid_fields(condition: Condition) -> list[str]:
    """Nama field sensor yang di luar rentang masuk akal (NaN ikut tertangkap). Yang tidak diukur dilewati."""
    nilai = {f: getattr(condition, f) for f in _BATAS}
    return [f for f, (bawah, atas) in _BATAS.items() if nilai[f] is not None and not bawah <= nilai[f] <= atas]


def _kekuningan(warna: str) -> bool:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", warna):
        return False
    hue, _, saturasi = colorsys.rgb_to_hls(*(int(warna[i : i + 2], 16) / 255 for i in (1, 3, 5)))
    return hue * 360 < 80 and saturasi > 0.2  # mencakup BWD skala 2 dan 3 di form, bukan 4 dan 5


def build_queries(condition: Condition) -> list[tuple[str, str, set[str]]]:
    """Return 1-4 (nama, kueri, kategori). Catatan petani hanya memilih, tidak pernah jadi kueri."""
    tidak_valid = invalid_fields(condition)
    ph = None if "ph" in tidak_valid else condition.ph
    lembap = None if "humidity" in tidak_valid else condition.humidity
    teks = " ".join([*condition.leaf_condition, condition.notes or ""]).lower().replace("_", " ")

    hasil: list[tuple[str, str, set[str]]] = []
    for nama, pola, kueri, kategori in _TOPIK:
        cocok = re.search(pola, teks)
        if cocok and not (nama == "jerami" and any(h[0] == "asem" for h in hasil)):
            hasil.append((nama, kueri.format(match=cocok[0]), kategori))

    kering = bool(
        re.search(r"retak|kekeringan|tanah[\w ]{0,10}(kering|mengering)|irigasi mati|tidak ada air", teks)
    ) or (lembap is not None and lembap < 30)
    if kering:
        lanjutan = (
            "bunting berbunga harus tergenang drought at flowering keep field flooded"
            if condition.phase == "generatif"
            else "berselang kapan harus diairi drought safe alternate wetting drying"
        )
        hasil.append(("kering", "kekeringan tanah retak pengairan " + lanjutan, _A))
    elif re.search(r"tergenang|genangan", teks) or (lembap is not None and lembap > 85):
        hasil.append((
            "genang",
            "sawah tergenang terus drainase pengairan berselang basah kering akar "
            "alternate wetting drying continuous flooding drain the field",
            _A,
        ))

    if re.search(r"panas|hampa", teks):
        hasil.append((
            "panas",
            "suhu tinggi saat antesis gabah hampa high temperature anthesis spikelet sterility",
            {"suhu_iklim", "air_dan_iklim"},
        ))
    elif re.search(r"dingin", teks):
        hasil.append((
            "dingin",
            "suhu rendah cekaman dingin gabah hampa low temperature spikelet sterility",
            {"suhu_iklim", "varietas"},
        ))

    if ph is not None and ph < 5.5:
        hasil.append((
            "masam",
            "tanah sawah masam pH rendah pengapuran dolomit berdasarkan uji tanah pH naik setelah digenangi",
            {"ph_tanah", "keracunan_hara", "pemupukan", "pedoman_resmi"},
        ))
        hasil.append(("masam_genang", "perubahan pH tanah sawah masam setelah penggenangan", {"ph_tanah"}))
    elif ph is not None and ph > 7.0:  # padi sawah irigasi S1 5,5-7,0 (Petunjuk Teknis Evaluasi Lahan, 2011); sama dengan dashboard
        hasil.append((
            "basa",
            "kahat seng tanah alkalis pH tinggi zinc deficiency high pH calcareous alkaline soil",
            {"keracunan_hara", "gejala_defisiensi", "phsl"},
        ))

    if not hasil and condition.phase != "pemasakan" and _kekuningan(condition.leaf_color):
        hasil.append(("warna", "daun padi menguning pucat gejala kahat nitrogen belerang", _G))

    if any(h[0] in _MENDESAK for h in hasil):
        hasil = hasil[:4]
        if len(hasil) == 1:
            if hasil[0][0] in ("bercak", "hama"):
                hasil.append((
                    "n_berlebih",
                    "pemupukan nitrogen urea berlebihan memperparah penyakit blas hawar daun wereng "
                    "pemupukan berimbang",
                    _P | {"pemupukan"},
                ))
            elif condition.phase == "generatif":
                hasil.append((
                    "air_berbunga",
                    "pengairan saat berbunga pertahankan genangan keep field flooded at flowering",
                    _A,
                ))
            elif hasil[0][0] != "kering":  # tanah kering jangan dicarikan saran drainase
                hasil.append((
                    "drainase",
                    "drainase keringkan petakan pengairan berselang basah kering drain the field",
                    _A,
                ))
        return hasil

    hasil = [*hasil[:3], ("fase", *_FASE[condition.phase])]
    if len(hasil) < 2:
        hasil.append((
            "uji_tanah",
            "uji tanah sawah PUTS status hara P K rekomendasi pemupukan spesifik lokasi",
            {"alat_uji_tanah", "analisis_tanah", "pedoman_resmi", "phsl"},
        ))
    return hasil
