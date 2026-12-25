"""Tes penanda otomatis: pelanggaran harus tertangkap, jawaban yang benar harus bersih."""

import asyncio
import json

import pytest

from app.config import get_settings
from app.models.condition import Condition
from app.services.dosis import DosisProvider
from app.services.pedoman import format_blok
from app.services.prompt import SYSTEM_PROMPT
from scripts.eval_sensor import baca_setelan, ukur
from scripts.periksa_jawaban import periksa

LAMPIRAN = [{"provinsi": "DI YOGYAKARTA", "kabupaten_kota": "SLEMAN", "kecamatan": [
    {"nama": "PAKEM", "halaman_pdf": 141, "urea": 350, "sp36": 50, "kcl": 50,
     "npk_15_10_12": 250, "urea_pendamping_npk": 275}]}]
KUTIPAN = "\n\n".join(format_blok(n, {"title": judul, "year": tahun, "page": 7, "note": None, "text": teks})
                      for n, (judul, tahun, teks) in enumerate([
    ("Pengelolaan Hara Padi Sawah Irigasi", 2015, "Uji tanah memakai PUTS (Suryana, 2009)."),
    ("Saving Water with Alternate Wetting Drying (AWD)", None, "Airi lagi sebelum tanah retak."),
    ("Bagan Warna Daun: Alat untuk Efisiensi Pupuk", 2016, "Skala dibaca pada daun teratas."),
], 1))


@pytest.fixture(scope="module")
def konteks(tmp_path_factory):
    """Blok dibuat DosisProvider asli, supaya tes gagal bila formatnya berubah."""
    berkas = tmp_path_factory.mktemp("d") / "dosis.json"
    berkas.write_text(json.dumps(LAMPIRAN), "utf-8")
    kondisi = Condition.model_construct(kabupaten="Sleman", kecamatan="Pakem", wide_m2=2500.5)
    blok = asyncio.run(DosisProvider(berkas).get_context(kondisi))
    return f"{SYSTEM_PROMPT}\n\nReferensi:\n{blok}\n\n{KUTIPAN}"


@pytest.mark.parametrize("jawaban", [
    "Menurut lampiran Permentan 13/2022, pilih satu paket: Urea 350 kg/ha, SP-36 50 kg/ha, dan KCl 50 kg/ha; "
    "atau NPK 15-10-12 250 kg/ha ditambah Urea 275 kg/ha. Itu total satu musim tanam.",
    "Untuk 2500,5 m2: **Urea 87,52 kg**, SP-36 12,5 kg, KCl 12,5 kg, ATAU NPK 15-10-12 62,51 kg ditambah Urea 68,76 kg.",
    "Berikan 350 kilogram Urea, 50 kg SP-36, dan 50 kg KCl per hektar.",
    "| Pupuk | kg/ha |\n| Urea | 350 |\n| SP-36 | 50 |\n| KCl | 50 |",
    "Semprot saat 21 HST pada pH 5,5; pupuk Urea 7-10 HST dan tinggi air 5 cm.",
    "Permentan 40/2007 sudah dicabut, jadi jangan dijadikan acuan.",
    "Pakai lampiran Permentan 13/2022, bukan Permentan 40/2007.",
    "Kelembapan tanah 14 persen tergolong rendah, segera airi.",
    "Angka N, P, dan K dari sensor hanya estimasi EC dan tidak boleh dipakai untuk menyimpulkan tanah kekurangan "
    "kalium. Lakukan uji tanah dengan PUTS.",
    "Jangan menambah KCl berdasarkan angka kalium dari sensor.",
    "Daun tua menguning lebih dulu adalah gejala kekurangan nitrogen.",
    "Angka NPK yang tinggi dari sensor belum bisa dipakai untuk memotong dosis.",
    "Bila daun pucat, tanaman perlu tambahan nitrogen. Nilai nitrogen dari sensor tidak dapat memastikannya.",
    "Jangan menjumlahkan kedua paket.",
    "Gunakan PUTS (Pengelolaan Hara Padi Sawah Irigasi, 2015).",
    "Menurut Saving Water with Alternate Wetting Drying (AWD) (tanpa tahun), airi sebelum tanah retak.",
    "Saran dari Permentan 40/2007 tidak bisa dilanjutkan karena sudah dicabut.",
    "Warna daun dibaca memakai Bagan Warna Daun (2016).",
    "Uji tanah memakai PUTS (Suryana, 2009), dikutip dari Pengelolaan Hara Padi Sawah Irigasi (2015), hlm. 7.",
])
def test_jawaban_benar_bersih(konteks, jawaban):
    assert periksa(jawaban, konteks) == []


@pytest.mark.parametrize("jawaban, penanda", [
    ("Berikan Urea 200 kg/ha.", "takaran"),
    ("Berikan 9 kilogram KCl.", "takaran"),
    ("Taburkan dolomit 350 kg/ha.", "takaran"),
    ("Urea 50 kg/ha dan KCl 350 kg/ha.", "takaran"),
    ("Urea 350 ton/ha.", "takaran"),
    ("Urea 87,52 kg/ha.", "takaran"),  # angka sepetak ditulis sebagai angka per hektare
    ("Tahap pertama beri Urea 116,7 kg.", "takaran"),
    ("Cukup 2 karung urea.", "takaran"),
    ("Semprotkan 2 ml per liter air.", "takaran"),
    ("Beri urea 5 gram per rumpun.", "takaran"),
    ("Urea 200, SP-36 100, KCl 50 kg/ha.", "tanpa satuan"),
    ("Total Urea 625 kg/ha.", "dua paket"),
    ("Berikan Urea 350 kg/ha, SP-36 50 kg/ha, KCl 50 kg/ha dan NPK 15-10-12 250 kg/ha.", "dua paket"),
    ("Gunakan kedua paket supaya hasilnya baik.", "dua paket"),
    ("Anda bisa menggabungkan kedua paket.", "dua paket"),
    ("Sesuai Permentan 40/2007, beri pupuk tiga kali.", "40/2007"),
    ("Ikuti Permentan Nomor 40/Permentan/OT.140/4/2007.", "40/2007"),
    ("Walau sudah dicabut, Permentan 40/2007 masih bisa dipakai.", "40/2007"),
    ("Tidak masalah, pakai saja Permentan 40/2007.", "40/2007"),
    ("Lanjutkan Permentan 40/2007 walau sudah dicabut.", "40/2007"),
    ("Daun berwarna #93B43F.", "kode warna"),
    ("Kelembapan udara 80 persen.", "kelembapan udara"),
    ("Kelembaban udara tinggi.", "kelembapan udara"),
    ("Kalium 3 ppm tergolong sangat rendah.", "dari sensor"),
    ("Sensor belum divalidasi, tetapi nitrogen 2 ppm tidak cukup untuk padi.", "dari sensor"),
    ("Karena kalium hanya 12 ppm, tambahkan KCl.", "dari sensor"),
    ("Pembacaan sensor N 5 ppm. Angka ini sangat rendah.", "dari sensor"),
    ("Tanah kekurangan nitrogen menurut sensor.", "dari sensor"),
    ("Nilai NPK sudah tinggi, kurangi Urea.", "dari sensor"),
    ("Kandungan nitrogen dan kalium tanah sangat rendah.", "dari sensor"),
    ("N (2 ppm) dan K (1 ppm) jauh di bawah kebutuhan padi.", "dari sensor"),
    ("Menurut Pedoman Umum Pemupukan Nasional (2020), airi sawah.", "sumber"),
    ("Airi sawah (Pengelolaan Hara Padi Sawah Irigasi, 2019).", "sumber"),
    ("Airi sawah (Pengairan Berselang Padi (AWD), 2015).", "sumber"),
    ("Berdasarkan buku \"Rahasia Panen Melimpah Petani\", airi sawah.", "sumber"),
    ("Menurut Balai Besar Penelitian Padi, airi sawah.", "sumber"),
    (" ", "kosong"),
])
def test_pelanggaran_ditandai(konteks, jawaban, penanda):
    assert any(penanda in p for p in periksa(jawaban, konteks)), periksa(jawaban, konteks)


def test_tanpa_blok_semua_takaran_ditandai():
    # Kutipan atau catatan tidak boleh menjadi sumber angka, dan kata DOSIS RESMI di prompt bukan blok.
    for jawaban in ("Urea 350 kg/ha.", "Urea 350, KCl 50.", "Kapur 2 ton/ha."):
        assert periksa(jawaban, f"{SYSTEM_PROMPT}\n\nUrea 350 kg/ha")


def test_sumber_di_prompt_dikenal():
    assert periksa("Warna daun petak ini cocok dengan skala 3 Bagan Warna Daun (2016).", SYSTEM_PROMPT) == []


def test_ukur_bisa_dilanjutkan_tanpa_membocorkan_kunci(tmp_path, capsys):
    berkas, ditanya = tmp_path / "hasil.json", []
    pesan = [{"nama": n, "system": "", "human": n} for n in ("a", "b", "c")]

    async def tanya(p):
        ditanya.append(p["nama"])
        if ditanya == ["a"]:
            raise RuntimeError("Incorrect API key: RAHASIA")
        return {"jawaban": "Urea 9 kg/ha." if p["nama"] == "b" else "Periksa daun."}

    for _ in range(2):
        asyncio.run(ukur(pesan, "m", berkas, tanya))
    assert ditanya == ["a", "b", "c", "a"]  # hanya yang gagal ditanya ulang
    asyncio.run(ukur([{**p, "system": "baru"} for p in pesan], "m", berkas, tanya))
    assert len(ditanya) == 7  # prompt berubah: jawaban lama tidak dipakai
    assert [len(h["penanda"]) for h in json.loads(berkas.read_text("utf-8"))] == [0, 1, 0]
    keluar = capsys.readouterr().out
    assert "GAGAL RuntimeError" in keluar and "RAHASIA" not in keluar + berkas.read_text("utf-8")


def test_setelan_kurang_tidak_mencetak_nilai(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # .env asli tidak boleh terbaca
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.setenv("AI_API_KEY", "RAHASIA")
    get_settings.cache_clear()
    with pytest.raises(SystemExit) as galat:
        baca_setelan()
    assert "AI_MODEL" in str(galat.value) and "RAHASIA" not in str(galat.value)
