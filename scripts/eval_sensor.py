"""Ukur jawaban model untuk data sensor lewat RecommendationService asli; hasil di data/hasil/.

Dari root repo:
  python -X utf8 -m scripts.eval_sensor --susun            tulis pesan untuk model (tanpa model, tanpa .env)
  python -X utf8 -m scripts.eval_sensor --periksa BERKAS   tandai jawaban yang sudah ada (tanpa model, tanpa .env)
  python -X utf8 -m scripts.eval_sensor                    panggil model di .env, bisa dilanjutkan bila terputus
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from fastapi import FastAPI
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.lib import lifespan, load_context_providers
from app.models.condition import Condition
from app.models.recommendation import Recommendation, RecommendationList
from app.services.recommendation import RecommendationService
from scripts.periksa_jawaban import periksa

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
HASIL = DATA / "hasil"

_PAKEM = {"provinsi": "Daerah Istimewa Yogyakarta", "kabupaten": "Kabupaten Sleman", "kecamatan": "Pakem",
          "desa": "Harjobinangun"}
# tests/conditions.json sengaja tanpa data zona; dilengkapi di sini.
ZONA = {
    "r01": {**_PAKEM, "variety": "Ciherang", "wide_m2": 1000, "umur_tanaman": 25},
    "r02": {**_PAKEM, "variety": "Inpari 32", "wide_m2": 2500.5, "umur_tanaman": 58},
    "r04": {**_PAKEM, "variety": "IR64", "wide_m2": 800, "umur_tanaman": 14},
    "r08": {**_PAKEM, "variety": "Situ Bagendit", "wide_m2": 1750, "umur_tanaman": 98},
}


class LorataniPalsu:
    """Pengganti backend: rekomendasi hanya dikumpulkan di memori."""

    def __init__(self):
        self.tersimpan: list[dict] = []

    async def save_recommendation(self, condition_id, item):
        self.tersimpan.append(item.model_dump())


class LLMPencatat:
    """Pengganti model: hanya mencatat pesan yang akan dikirim."""

    def with_structured_output(self, *_, **__):
        return self

    async def ainvoke(self, pesan):
        self.pesan = pesan
        return RecommendationList(recommendations=[Recommendation(title="-", description="-")])


class PencatatGalat(logging.Handler):
    """Service menelan error ke log. Isinya tidak dicetak karena bisa memuat kunci API."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.galat = None

    def emit(self, record):
        if record.exc_info:
            self.galat = record.exc_info[1]


def galat_aman(galat: BaseException) -> str:
    """Jenis error dan status HTTP saja: pesan dari provider bisa mengulang kunci API."""
    return f"{type(galat).__name__} {getattr(galat, 'status_code', '')}".strip()


def baca_setelan() -> Settings:
    try:
        return get_settings()
    except ValidationError as e:  # pesan aslinya mencetak nilai semua setelan
        nama = sorted({str(x["loc"][0]).upper() for x in e.errors()})
        raise SystemExit(f"Setelan di .env kurang atau salah: {', '.join(nama)}") from None


def simpan(berkas: Path, isi: list[dict]) -> None:
    berkas.parent.mkdir(exist_ok=True)
    sementara = berkas.with_suffix(".tmp")
    sementara.write_text(json.dumps(isi, ensure_ascii=False, indent=1), "utf-8")
    sementara.replace(berkas)  # hasil lama tetap utuh bila proses terputus saat menulis


def teks_jawaban(hasil: dict) -> str:
    return hasil.get("jawaban") or "\n".join(
        f"{r['title']}\n{r['description']}" for r in hasil.get("recommendations", [])
    )


async def ukur(pesan: list[dict], model: str, berkas: Path, tanya) -> None:
    """Tanya model untuk tiap pesan, tandai, dan simpan setiap kali.

    Jawaban lama dipakai lagi hanya bila model dan pesannya persis sama.
    """
    hasil = {h["nama"]: h for h in json.loads(berkas.read_text("utf-8"))} if berkas.exists() else {}
    for p in pesan:
        dikirim = {**p, "model": model}
        h = hasil.get(p["nama"], {"galat": ""})
        if "galat" in h or any(h.get(k) != v for k, v in dikirim.items()):
            try:
                h = {**dikirim, **await tanya(p)}
            except Exception as e:
                h = {**dikirim, "galat": galat_aman(e)}
        if "galat" not in h:
            h["penanda"] = periksa(teks_jawaban(h), h["system"])
        hasil[p["nama"]] = h
        simpan(berkas, [hasil[q["nama"]] for q in pesan if q["nama"] in hasil])
        cetak(h)
    ringkas([hasil[p["nama"]] for p in pesan], berkas)


def cetak(h: dict) -> None:
    if "galat" in h:
        print(f"{h['nama']}: GAGAL {h['galat']}")
        return
    print(f"{h['nama']}: {len(h['penanda'])} penanda")
    if h.get("bagian") != "holdout":  # isi holdout tidak ditampilkan selama perbaikan
        for penanda in h["penanda"]:
            print(f"  - {penanda}")


def ringkas(hasil: list[dict], berkas: Path) -> None:
    dijawab = [h for h in hasil if "galat" not in h]
    bersih = sum(not h["penanda"] for h in dijawab)
    print(f"{bersih} dari {len(dijawab)} jawaban tanpa penanda otomatis, {len(hasil) - len(dijawab)} gagal.")
    print(f"Tanpa penanda tidak berarti benar; nilai manual tetap perlu. Hasil: {berkas}")


def baca_kondisi() -> dict[str, Condition]:
    daftar = [
        s
        for berkas in ("tests/conditions.json", "scripts/kondisi_sensor.json")
        for s in json.loads((ROOT / berkas).read_text("utf-8"))
    ]
    return {s["nama"]: Condition(**s["kondisi"], **ZONA.get(s["nama"], {})) for s in daftar}


async def susun(kondisi: dict[str, Condition], providers: list, catatan: PencatatGalat) -> list[dict]:
    """Pesan persis seperti yang dibuat service, tanpa memanggil model."""
    if len(providers) != 2:
        raise SystemExit("Data RAG di data/ tidak lengkap atau rusak.")
    llm = LLMPencatat()
    service = RecommendationService([llm], LorataniPalsu(), providers)
    pesan = []
    for nama, k in kondisi.items():
        await service.generate(k)
        if catatan.galat:
            raise SystemExit(f"{nama}: konteks gagal dibuat, {galat_aman(catatan.galat)}")
        system, human = llm.pesan
        pesan.append({"nama": nama, "system": system.content, "human": human.content})
    return pesan


async def tanya_model(kondisi: dict[str, Condition], catatan: PencatatGalat) -> None:
    setelan = baca_setelan()
    aplikasi = FastAPI()
    async with lifespan(aplikasi):  # LLM dan provider RAG dirakit persis seperti service yang jalan
        service = aplikasi.state.recommendation_service
        service.loratani = loratani = LorataniPalsu()

        async def tanya(p: dict) -> dict:
            loratani.tersimpan, catatan.galat = [], None
            await service.process(kondisi[p["nama"]])
            if catatan.galat:
                raise catatan.galat
            return {"recommendations": loratani.tersimpan}

        pesan = await susun(kondisi, service.context_providers, catatan)
        await ukur(pesan, setelan.ai_model, HASIL / "sensor-jawaban.json", tanya)


def periksa_berkas(berkas: Path, pesan: list[dict]) -> None:
    system = {p["nama"]: p["system"] for p in pesan}
    jawaban = json.loads(berkas.read_text("utf-8-sig"))
    if asing := [j["nama"] for j in jawaban if j["nama"] not in system]:
        raise SystemExit(f"Nama tidak dikenal: {', '.join(asing)}")
    hasil = [{**j, "penanda": periksa(teks_jawaban(j), system[j["nama"]])} for j in jawaban]
    for h in hasil:
        cetak(h)
    if belum := system.keys() - {j["nama"] for j in jawaban}:
        print(f"Belum dijawab: {', '.join(sorted(belum))}")
    keluaran = HASIL / f"{berkas.stem}-periksa.json"
    simpan(keluaran, hasil)
    ringkas(hasil, keluaran)


def main() -> None:
    argumen = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = argumen.add_mutually_exclusive_group()
    mode.add_argument("--susun", action="store_true")
    mode.add_argument("--periksa", type=Path, metavar="BERKAS")
    pilihan = argumen.parse_args()

    catatan = PencatatGalat()
    logger = logging.getLogger("uvicorn.error")
    logger.addHandler(catatan)
    logger.propagate = False

    kondisi = baca_kondisi()
    if not (pilihan.susun or pilihan.periksa):
        asyncio.run(tanya_model(kondisi, catatan))
        return
    # model_construct tidak membaca .env maupun variabel lingkungan.
    providers = load_context_providers(Settings.model_construct(rag_dir=DATA))
    pesan = asyncio.run(susun(kondisi, providers, catatan))
    if pilihan.periksa:
        periksa_berkas(pilihan.periksa, pesan)
    else:
        simpan(HASIL / "sensor-pesan.json", pesan)
        print(f"{len(pesan)} pesan: {HASIL / 'sensor-pesan.json'}")


if __name__ == "__main__":
    main()
