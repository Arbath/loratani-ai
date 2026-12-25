"""Dosis resmi padi per kecamatan dari lampiran Permentan 13/2022."""

import json
import logging
import re
from pathlib import Path

from app.models.condition import Condition

logger = logging.getLogger("uvicorn.error")

_AWALAN_KABUPATEN = re.compile(
    r"\s*(kabupaten|kab|kota|kotamadya|kodya)\b\.?(?:\s*(?:administrasi|adm)\b\.?)?", re.I
)
_AWALAN_KECAMATAN = re.compile(r"\s*(?:kecamatan|kec|distrik|kapanewon|kemantren)\b\.?", re.I)
_ALIAS = {"mamujuutara": "pasangkayu", "malukutenggarabarat": "kepulauantanimbar",
          "toba": "tobasamosir", "mahakamulu": "mahakamhulu",
          "kepulauansiautagulandangbiaro": "siautagulandangbiaro"}
_KOLOM_DOSIS = ("urea", "sp36", "kcl", "npk_15_10_12", "urea_pendamping_npk")


def _normalisasi(nama: str) -> str:
    nama = nama.casefold().replace("kep.", "kepulauan").replace("pp.", "pulau pulau")
    return re.sub(r"[^a-z0-9]", "", nama)


def _jenis_lampiran(nama: str) -> tuple[str, str]:
    """Return (jenis, nama tanpa awalan) untuk satu nama kabupaten/kota di lampiran."""
    if nama == "PALANGKA RAYA":
        return "kota", nama
    if nama.startswith("KOTA ") and nama != "KOTA BARU":
        return "kota", nama.removeprefix("KOTA ")
    return "kabupaten", nama


def _tambah(indeks: dict, kunci: str, baris: dict) -> None:
    # A key that resolves to two different doses is ambiguous and must not be guessed.
    if kunci not in indeks:
        indeks[kunci] = baris
    elif indeks[kunci] and any(indeks[kunci][k] != baris[k] for k in _KOLOM_DOSIS):
        indeks[kunci] = None


class DoseTable:
    def __init__(self, path_json: Path):
        self.wilayah: dict[tuple[str, str], dict[str, dict | None]] = {}
        for grup in json.loads(Path(path_json).read_text("utf-8-sig")):
            jenis, nama = _jenis_lampiran(grup["kabupaten_kota"])
            lengkap, bagian = {}, {}
            for kecamatan in grup["kecamatan"]:
                baris = {
                    **{k: kecamatan[k] for k in ("nama", "halaman_pdf", *_KOLOM_DOSIS)},
                    "provinsi": grup["provinsi"],
                    "wilayah": f"{jenis.upper()} {nama}",
                }
                _tambah(lengkap, _normalisasi(baris["nama"]), baris)
                if "/" in baris["nama"]:
                    for potong in baris["nama"].split("/"):
                        _tambah(bagian, _normalisasi(potong), baris)
            # Full names win over "/" parts.
            self.wilayah[jenis, _normalisasi(nama)] = bagian | lengkap

    def lookup(self, kabupaten: str | None, kecamatan: str | None) -> dict | None:
        """Exact match only: a wrong district would mean a wrong dose.

        @return baris lampiran plus provinsi dan wilayah, atau None.
        """
        if not kabupaten or not kecamatan:
            return None
        utuh = _normalisasi(kabupaten)
        awalan = _AWALAN_KABUPATEN.match(kabupaten)
        if awalan and ("kabupaten", utuh) in self.wilayah:  # "Kota Baru" is a kabupaten
            calon = [("kabupaten", utuh)]
        else:
            nama = _normalisasi(kabupaten[awalan.end() :]) if awalan else utuh
            nama = _ALIAS.get(nama, nama)
            if not awalan:
                jenis = ("kabupaten", "kota")
            elif awalan[1].lower() in ("kabupaten", "kab"):
                jenis = ("kabupaten",)
            else:
                jenis = ("kota",)
            calon = [(j, nama) for j in jenis if (j, nama) in self.wilayah]
        prefiks = _AWALAN_KECAMATAN.match(kecamatan)
        kunci = _normalisasi(kecamatan[prefiks.end() :] if prefiks else kecamatan)
        # "Bogor" alone may be a kabupaten or a kota; the district name decides, else no guess.
        calon = [c for c in calon if kunci in self.wilayah[c]]
        baris = self.wilayah[calon[0]][kunci] if len(calon) == 1 else None
        return dict(baris) if baris else None


def _untuk_luas(baris: dict, luas_m2: float | None) -> str:
    """Hitung kebutuhan sepetak di sini, supaya model tidak perlu berhitung sendiri."""
    # Outside 1 m2 to 1,000 ha the area is a typing or unit mistake; NaN fails this check too.
    if luas_m2 is None or not 1 <= luas_m2 <= 10_000_000:
        return ""

    def angka(nilai: float) -> str:
        return f"{nilai:.2f}".rstrip("0").rstrip(".").replace(".", ",")

    urea, sp36, kcl, npk, pendamping = (angka(baris[k] * luas_m2 / 10_000) for k in _KOLOM_DOSIS)
    return (
        f"Untuk luas lahan ini ({angka(luas_m2)} m2), dalam kg: Urea {urea}, SP-36 {sp36}, KCl {kcl}; "
        f"ATAU NPK 15-10-12 {npk} ditambah Urea {pendamping}.\n"
    )


class DosisProvider:
    def __init__(self, path_json: Path):
        self.tabel = DoseTable(path_json)

    async def get_context(self, condition: Condition) -> str:
        baris = self.tabel.lookup(condition.kabupaten, condition.kecamatan)
        if baris is None:
            if condition.kabupaten and condition.kecamatan:
                logger.warning(
                    "Dosis tidak ditemukan: %.80r, %.80r", condition.kabupaten, condition.kecamatan
                )
            return ""

        # Every name comes from the appendix, never from the request.
        tempat = f"Kecamatan {baris['nama']}, {baris['wilayah']}, Provinsi {baris['provinsi']}"
        if None in (baris[k] for k in _KOLOM_DOSIS):
            return (
                f"Lampiran Permentan 13/2022 tidak mencantumkan dosis untuk {tempat}. "
                "Jangan menyebut angka dosis."
            )
        return (
            f"=== DOSIS RESMI (lampiran Permentan 13/2022, halaman PDF {baris['halaman_pdf']}) ===\n"
            f"Padi sawah, {tempat}. Satuan kg/ha, total satu musim tanam (bukan sekali tebar). "
            "Pilih SATU paket, jangan dijumlahkan:\n"
            f"- Paket pupuk tunggal: Urea {baris['urea']}, SP-36 {baris['sp36']}, KCl {baris['kcl']}.\n"
            f"- Paket majemuk: NPK 15-10-12 {baris['npk_15_10_12']} "
            f"ditambah Urea {baris['urea_pendamping_npk']}.\n"
            f"{_untuk_luas(baris, condition.wide_m2)}"
            "Angka N, P, K dari sensor tidak boleh mengubah dosis ini.\n"
            "=== AKHIR DOSIS RESMI ==="
        )
