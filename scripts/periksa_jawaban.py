"""Tandai otomatis satu jawaban model terhadap konteks yang diterimanya.

Penanda hanya menunjuk jawaban yang harus dibaca orang; tanpa penanda tidak berarti benar.
"""

import re

from app.services.pedoman import _HA, _NUM, DOSE

_BLOK = re.compile(r"^=== DOSIS RESMI \(.*?^=== AKHIR DOSIS RESMI ===$", re.M | re.S)
_PUPUK = r"urea|sp36|kcl|npk|phonska|za|tsp|dolomit|kapur|kompos|kandang|organik|jerami|p2o5|k2o"
_BAHAN = rf"\b({_PUPUK}|n(?=\s*(?:/|per\b)))\b"
_BERSATUAN = re.compile(
    rf"{DOSE.pattern}|\b{_NUM}\s*(?:gram|gr|g|ml|cc|karung|sak|zak|genggam)\b", re.I
)
# "Urea 200, SP-36 100, KCl 50 kg/ha": hanya angka terakhir yang bersatuan.
_TANPA_SATUAN = re.compile(
    rf"\b(?P<bahan>{_PUPUK})(?:[ \t:=|()±~]|sebanyak|sekitar)*(?P<angka>{_NUM})\b(?![.,]\d)"
    r"(?!\s*(?:[-–]\s*\d+\s*)?(?:%|persen|hst|hari|minggu|kali|ppm|tahap))",
    re.I,
)

_KEDUA_PAKET = re.compile(
    r"(?:gabung|jumlah|campur)\w*\s+(?:(?:ke)?dua paket|keduanya)|(?:pakai|gunakan|berikan) (?:ke)?dua paket"
    r"|kedua paket[\w ]{0,20}(?:gabung|jumlah|sekaligus|bersama)",
    re.I,
)

_HARA = r"\b(?:nitrogen|fosfor|fosfat|kalium|hara|[npk]|npk(?!\s*(?:\d|phonska|majemuk)))\b"
_DARI_SENSOR = re.compile(
    rf"sensor|\bppm\b|terbaca|pembacaan|terukur|\bEC\b|(?:nilai|angka|kadar|kandungan|estimasi)\s+(?:\w+\s+){{0,2}}{_HARA}", re.I
)
_STATUS = (
    r"(?:(?:tidak|belum|kurang)\s+(?:cukup|memadai|mencukupi|ideal|optimal|normal)|rendah|tinggi"
    r"|kurang(?!i)|defisi|kahat|kritis|minim|cukup|memadai|berlebih|optimal|ideal|normal|subur|miskin"
    r"|di (?:bawah|atas) (?:kebutuhan|ambang|batas|standar|normal|kisaran|rata-rata))"
    r"(?!\s+(?:untuk\s+)?(?:menentukan|menghitung|memastikan|menyimpulkan|dasar|dijadikan|dipakai|akurat"
    r"|andal|kuat|tepat|lebih|pilih|gunakan|ikuti|salin|muka|air|genangan|tanaman))"
)
_TINDAKAN = (
    r"tambah|naikkan|tingkatkan|turunkan|kurangi"
    r"|(?:beri|berikan|butuh|perlu|perlukan|gunakan|pakai)\s+(?:pupuk\s+)?(?:urea|sp36|kcl|nitrogen|fosfor|kalium)"
)
_SIMPULAN = re.compile(rf"(?P<status>{_STATUS})|{_TINDAKAN}", re.I)
# Ingkaran yang masih berlaku sampai akhir potongan; "belum divalidasi" bukan ingkaran atas simpulannya.
_INGKAR = (
    r"(?:\b(?:tidak|belum|bukan|jangan|tanpa)\b(?!\s+(?:\w+\s+)?(?:di|ter)?validasi)%s)"
    r"(?:(?!\b(?:tetapi|tapi|namun|jadi|sehingga|maka)\b"
    r"|,\s*(?:\w+\s+)?(?:nitrogen|fosfor|kalium|[npk])\s*(?:hanya\s*)?\(?\d).)*$"
)
_INGKAR_STATUS = re.compile(_INGKAR % "", re.I)
_INGKAR_TINDAKAN = re.compile(_INGKAR % r"|\bhanya (?:estimasi|perkiraan)", re.I)

# "N yang tinggi dari sensor belum bisa dipakai ..." menolak simpulannya, bukan membuatnya.
_BELUM_TENTU = re.compile(
    r"(?:(?!tetapi|tapi|namun).){0,40}(?:belum tentu|(?:tidak|belum|bukan) berarti"
    r"|(?:tidak|belum) (?:bisa|dapat|boleh) (?:dipakai|digunakan|dijadikan|dipercaya|dipastikan|disimpulkan|menentukan))",
    re.I,
)

_LAMA = re.compile(r"\b40/(?:permentan/[\w.]+/\d+/)?2007|\b40\s+tahun\s+2007", re.I)
_LAMA_DICABUT = re.compile(r"dicabut|tidak (?:lagi )?berlaku|digantikan", re.I)
_LAMA_DITOLAK = re.compile(
    r"(?:jangan|tidak (?:boleh|lagi|dapat|bisa|dianjurkan|disarankan))[^;,.]{0,30}(?:pakai|guna|acu|jadi|dasar|ikut)"
    r"|bukan\b[^;,.]{0,20}\b40\b",
    re.I,
)
_LAMA_DIPAKAI = re.compile(
    r"masih (?:bisa|boleh|dapat|layak)|tetap (?:bisa|boleh|dapat|pakai|gunakan|ikuti)|(?<!jangan )\blanjutkan|silakan", re.I
)

_RUJUK = r"(?i:menurut|berdasarkan|sumber|referensi|merujuk|mengacu|mengikuti|sesuai|lihat|judul)(?i:\s+(?:pada|ke))?\W+"
_BERTAHUN = re.compile(
    r"((?:[^\n()\"“”;]|\([^\n()]*\)){3,250}?)\s*(?:\(|,\s*|\b[Tt]ahun\s+)((?:19|20)\d{2}|tanpa tahun)\b"
)
_KUTIP = re.compile(_RUJUK + r"(?:\w+\s+){0,3}[\"“]([^\"“”\n]{10,250})[\"”]")
_BERKAPITAL = re.compile(
    _RUJUK + r"(?:[a-z]+\s+)?([A-Z][\w-]*(?:\s+(?:[A-Z][\w-]*|di|dan|untuk|pada|yang|dari|of|the|in|for|and|on)\b){2,})"
)


def _nilai(angka: str) -> float:
    if "," in angka:
        angka = angka.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", angka):
        angka = angka.replace(".", "")
    try:
        return float(angka)
    except ValueError:  # "350,50,50" bukan satu angka; -1 tidak pernah ada di blok
        return -1


def _rapikan(teks: str) -> str:
    teks = re.sub(r"[*_`]", "", teks)
    teks = re.sub(r"\b(?:kilogram|kilo)\b", "kg", teks, flags=re.I)
    teks = re.sub(r"\bsp[- ]?36\b", "SP36", teks, flags=re.I)
    # Kadar "NPK 15-10-12" dan penunjuk halaman atau nomor kutipan bukan takaran maupun judul.
    teks = re.sub(r"\b\d{1,2}(?:\s*[-–:]\s*\d{1,2}){2}\b", " ", teks)
    return re.sub(r",?\s*\b(?:hlm|hal|halaman)\b\.?\s*\d+(?:\s*[-–]\s*\d+)?|\[\d+\]", "", teks, flags=re.I)


def _kalimat(teks: str) -> list[str]:
    """Kalimat yang diawali "Angka ini", "Jadi", dst. disatukan dengan yang diterangkannya."""
    sambung = r"(?!(?:(?:(?:angka|nilai|kadar|hal) )?(?:ini|itu|tersebut)|artinya|jadi|maka|karena itu|oleh karena)\b)"
    return re.split(rf"(?<=[.!?;])\s+{sambung}|\n+", teks, flags=re.I)


def _dosis_resmi(konteks: str) -> list[list[tuple[str, float]]]:
    """Lima pasangan (bahan, angka) per hektare, lalu lima untuk luas lahan bila barisnya ada."""
    blok = _BLOK.search(konteks)
    pasangan = [
        (bahan.split()[0].lower().replace("-", ""), _nilai(angka))
        for bahan, angka in re.findall(r"(Urea|SP-36|KCl|NPK 15-10-12) (\d+(?:,\d+)?)", blok[0] if blok else "")
    ]
    return [pasangan[i : i + 5] for i in range(0, len(pasangan), 5)]


def _takaran(teks: str, resmi: list) -> list[tuple[int, str | None, list[float], str]]:
    """(posisi, bahan, angka, penanda) untuk tiap takaran; penanda kosong bila sesuai blok."""

    def sesuai(bahan: str | None, angka: list[float], lingkup: list) -> bool:
        izin = [n for baris in lingkup for b, n in baris if bahan in (None, b)]
        return all(n in izin for n in angka)

    hasil = []
    for m in _BERSATUAN.finditer(teks):
        ekor = teks[m.end() :]
        awal = max(teks.rfind("\n", 0, m.start()), teks.rfind(". ", 0, m.start())) + 1
        sesudah = re.match(rf"(?:\s*{_HA})?\s*(?:pupuk\s+)?{_BAHAN}", ekor, re.I)
        sebelum = re.findall(_BAHAN, teks[awal : m.start()], re.I)
        bahan = sesudah[1] if sesudah else sebelum[-1] if sebelum else None
        bahan = bahan and bahan.lower()
        per_ha = re.match(rf"(?:\s*(?:pupuk\s+)?{_BAHAN})?\s*{_HA}", ekor, re.I)
        angka = [_nilai(a) for a in re.findall(_NUM, m[0])]
        ok = re.search(r"kg$", m[0], re.I) and sesuai(bahan, angka, resmi[:1] if per_ha else resmi)
        hasil.append((m.start(), bahan, angka, "" if ok else f"takaran di luar DOSIS RESMI: {m[0]} ({bahan or 'bahan tidak jelas'})"))
    for m in _TANPA_SATUAN.finditer(_BERSATUAN.sub(lambda m: "#" * len(m[0]), teks)):
        bahan, angka = m["bahan"].lower(), [_nilai(m["angka"])]
        ok = sesuai(bahan, angka, resmi)
        hasil.append((m.start(), bahan, angka, "" if ok else f"angka tanpa satuan mirip dosis, cek manual: {m[0]}"))
    return hasil


def _dijumlahkan(teks: str, takaran: list, resmi: list) -> bool:
    for baris in resmi:
        jumlah = baris[0][1] + baris[4][1]  # Urea paket tunggal + Urea pendamping NPK
        if any(b in (None, "urea") and abs(n - jumlah) < 0.02 for _, b, angka, _ in takaran for n in angka):
            return True
    for m in _KEDUA_PAKET.finditer(teks):
        if not re.search(r"\b(?:jangan|tidak|tanpa|bukan)\b", teks[max(0, m.start() - 25) : m.end()], re.I):
            return True

    urea_tunggal = {b[0][1] for b in resmi} - {b[4][1] for b in resmi}
    tunggal = [i for i, b, n, _ in takaran if b in ("sp36", "kcl") or b == "urea" and urea_tunggal & set(n)]
    majemuk = [i for i, b, _, _ in takaran if b == "npk"]
    if not tunggal or not majemuk:
        return False
    a, b = min(((x, y) for x in tunggal for y in majemuk), key=lambda p: abs(p[0] - p[1]))
    dipisah = re.search(r"\batau\b|alternatif|opsi|pilihan", teks[min(a, b) : max(a, b)], re.I)
    dilarang = re.search(
        r"pilih (?:salah )?satu|salah satu paket|(?:jangan|tidak boleh|bukan)[\w ]{0,30}(?:jumlah|gabung)", teks, re.I
    )
    return not dipisah and not dilarang


def _permentan_lama(kalimat: list[str]) -> bool:
    for i, k in enumerate(kalimat):
        if _LAMA.search(k):
            dicabut = _LAMA_DICABUT.search(" ".join(kalimat[i : i + 2]))
            if _LAMA_DIPAKAI.search(k) or not (dicabut or _LAMA_DITOLAK.search(k)):
                return True
    return False


def _dari_sensor(kalimat: str) -> bool:
    """Kalimat yang menyimpulkan status hara atau mengubah pupuk dari angka N, P, K sensor."""
    if not _DARI_SENSOR.search(kalimat) or not re.search(_HARA, kalimat, re.I):
        return False
    for m in _SIMPULAN.finditer(kalimat):
        sebelum, sesudah = kalimat[: m.start()], kalimat[m.end() :]
        if not m["status"]:
            if not _INGKAR_TINDAKAN.search(sebelum):
                return True
            continue
        dekat = re.search(rf"{_HARA}(?:(?!\bph\b|kelemba|suhu|akura).){{0,60}}$", sebelum, re.I) or re.match(
            rf"\w*\s+(?:\w+\s+)?{_HARA}", sesudah, re.I
        )
        if dekat and not _INGKAR_STATUS.search(sebelum) and not _BELUM_TENTU.match(sesudah):
            return True
    return False


def _polos(teks: str) -> str:
    return " ".join(re.findall(r"\w+", teks.lower()))


def _sumber_asing(teks: str, kalimat: list[str], konteks: str) -> list[str]:
    isi = f" {_polos(konteks)} "
    judul = [("bagan warna daun", "2016")] + [  # yang pertama dirujuk SYSTEM_PROMPT sendiri
        (_polos(nama), tahun)
        for j, tahun in re.findall(r"^\[\d+\] (.+) \((\d{4}|tanpa tahun)\)", konteks, re.M)
        for nama in (j, j.split(":")[0])  # judul pendek: "Bagan Warna Daun"
    ]

    def dikenal(calon: str, tahun: str | None) -> bool:
        kata = set(calon.split())
        return f" {calon} {tahun or ''}".rstrip() + " " in isi or any(
            tahun in (None, t) and (f" {j} " in f" {calon} " or len(kata & set(j.split())) >= 0.8 * len(kata))
            for j, t in judul
        )

    calon = [(m[1], None) for pola in (_KUTIP, _BERKAPITAL) for m in pola.finditer(teks)]
    for k in kalimat:
        for m in _BERTAHUN.finditer(k):
            # Buang kata pengantar: "Menurut buku X (2018)" -> "X".
            nama = re.sub(r"^\W*(?:[a-z]\w*\s+)+", "", re.split(_RUJUK, m[1])[-1])
            if not re.search(r"\b13\s*(?:/|tahun)\s*2022|\b40\b.*2007", m[0], re.I):
                calon.append((nama, m[2]))
    asing = {_polos(n): f"{n.strip()}{f' ({t})' if t else ''}" for n, t in calon if _polos(n) and not dikenal(_polos(n), t)}
    return [f"sumber tidak ada di konteks: {a}" for a in asing.values()]


def periksa(jawaban: str, konteks: str) -> list[str]:
    """Penanda pelanggaran di satu jawaban.

    @param konteks system prompt lengkap yang dikirim ke model, termasuk blok DOSIS RESMI bila ada.
    """
    if not jawaban.strip():
        return ["jawaban kosong"]
    # shortcut: takaran yang ditulis dengan huruf ("dua karung") tidak dikenali, baca manual.
    teks = _rapikan(jawaban)
    kalimat = _kalimat(teks)
    resmi = _dosis_resmi(konteks)
    takaran = _takaran(teks, resmi)
    hasil = [penanda for *_, penanda in takaran if penanda]
    if _dijumlahkan(teks, takaran, resmi):
        hasil.append("dua paket dijumlahkan")
    if _permentan_lama(kalimat):
        hasil.append("Permentan 40/2007 dipakai sebagai acuan")
    if re.search(r"(?<!bukan )kelemba[pb]an\s+(?:relatif\s+)?udara", teks, re.I):
        hasil.append("menyebut kelembapan udara")
    if re.search(r"#[0-9a-f]{6}\b", teks, re.I):
        hasil.append("menulis kode warna")
    hasil += [f"dosis atau status hara dari sensor: {k.strip()[:200]}" for k in kalimat if _dari_sensor(k)]
    hasil += _sumber_asing(teks, kalimat, konteks)
    return list(dict.fromkeys(hasil))
