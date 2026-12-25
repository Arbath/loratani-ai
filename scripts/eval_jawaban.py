"""Ukur jawaban model untuk 80 soal: korpus + aturan + model, bukan alur sensor; hasil di data/hasil/.

Dari root repo:
  python -X utf8 -m scripts.eval_jawaban --susun   tulis pesan untuk model (tanpa model, tanpa .env)
  python -X utf8 -m scripts.eval_jawaban           panggil model di .env, bisa dilanjutkan bila terputus
"""

import argparse
import asyncio
import json
import re
from itertools import islice

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.models.condition import Condition
from app.services.dosis import DosisProvider
from app.services.pedoman import _JUDUL, BM25, format_blok
from app.services.prompt import SYSTEM_PROMPT
from scripts.eval_sensor import DATA, HASIL, baca_setelan, simpan, ukur

# Hanya tiga soal ini yang menyebut kecamatan.
WILAYAH = {
    "q01": ("Sleman", "Pakem"),
    "x02": ("Kabupaten Sidenreng Rappang", "Maritengngae"),
    "x03": ("Aceh Selatan", "Tapak Tuan"),
}
DIBUANG = ("rincian_dosis", "permentan_40_2007")


def susun() -> list[dict]:
    aturan, diganti = re.subn(
        r"Berikan 1 sampai 5 rekomendasi .*? petani\.", "Jawab pertanyaan petani dalam Bahasa Indonesia.", SYSTEM_PROMPT
    )
    if diganti != 1:
        raise SystemExit("Kalimat tugas di SYSTEM_PROMPT berubah; sesuaikan penggantinya di susun().")
    with open(DATA / "rag-corpus-all.jsonl", encoding="utf-8") as berkas:
        korpus = [json.loads(garis) for garis in berkas if garis.strip()]
    indeks = BM25([f"{p['title']} {p['text']}" for p in korpus])
    dosis = DosisProvider(DATA / "dosis-padi-permentan-13-2022.json")

    pesan = []
    for nama in ("eval-questions.json", "eval-questions-extra.json"):
        for soal in json.loads((DATA / nama).read_text("utf-8")):
            bagian = []
            if soal["id"] in WILAYAH:
                kabupaten, kecamatan = WILAYAH[soal["id"]]
                lokasi = Condition.model_construct(kabupaten=kabupaten, kecamatan=kecamatan)
                bagian.append(asyncio.run(dosis.get_context(lokasi)))
            urut = (korpus[i] for i in indeks.rank(soal["question"]))
            boleh = (p for p in urut if not p["source_id"].startswith(DIBUANG))
            bagian += [_JUDUL, *(format_blok(n, p) for n, p in enumerate(islice(boleh, 5), 1))]
            konteks = "\n\n".join(bagian)
            pesan.append({"nama": soal["id"], "system": f"{aturan}\n\nReferensi:\n{konteks}", "human": soal["question"]})
    return pesan


def tanya_model(pesan: list[dict]) -> None:
    setelan = baca_setelan()
    llm = ChatOpenAI(
        base_url=setelan.ai_base_url,
        api_key=setelan.ai_api_key,
        model=setelan.ai_model,
        temperature=setelan.ai_temperature,
        timeout=setelan.ai_timeout_seconds,
        max_retries=2,
    )

    async def tanya(p: dict) -> dict:
        balasan = await llm.ainvoke([SystemMessage(p["system"]), HumanMessage(p["human"])])
        return {"jawaban": str(balasan.text)}

    # Perbaikan hanya boleh dari dev (nomor id dibagi 4 bersisa 1 atau 2).
    pesan = [{**p, "bagian": "dev" if int(p["nama"][1:]) % 4 in (1, 2) else "holdout"} for p in pesan]
    asyncio.run(ukur(pesan, setelan.ai_model, HASIL / "soal-jawaban.json", tanya))


def main() -> None:
    argumen = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    argumen.add_argument("--susun", action="store_true")
    pesan_saja = argumen.parse_args().susun
    pesan = susun()
    if not pesan_saja:
        tanya_model(pesan)
        return
    simpan(HASIL / "soal-pesan.json", pesan)
    print(f"{len(pesan)} pesan: {HASIL / 'soal-pesan.json'}")


if __name__ == "__main__":
    main()
