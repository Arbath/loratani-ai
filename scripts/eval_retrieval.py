"""Ukur pencarian pustaka: hit@1/5/10 dan MRR pada indeks polos dan tersaring.

Jalankan dari root repo: python -X utf8 -m scripts.eval_retrieval
Hanya angka ringkasan yang dicetak supaya soal holdout tidak terbaca.
"""

import json
from pathlib import Path

from app.services.pedoman import BM25, PedomanProvider

DATA = Path(__file__).resolve().parent.parent / "data"
BATAS = 50  # kunci di luar peringkat ini dihitung 0


def ringkas(peringkat: list[int | None]) -> tuple[int, int, int, float]:
    """hit@1, hit@5, hit@10, dan MRR; None berarti kunci tidak ditemukan."""
    hit = (sum(p is not None and p <= k for p in peringkat) for k in (1, 5, 10))
    return (*hit, sum(1 / p for p in peringkat if p) / len(peringkat))


def main() -> None:
    assert ringkas([1, 5, 10, None])[:3] == (1, 2, 3) and ringkas([2, None])[3] == 0.25

    korpus = DATA / "rag-corpus-all.jsonl"
    with open(korpus, encoding="utf-8") as berkas:
        semua = [json.loads(garis) for garis in berkas if garis.strip()]
    polos = BM25([f"{p['title']} {p['text']}" for p in semua])
    tersaring = PedomanProvider(korpus)
    indeks = (
        ("polos", semua, lambda q: [semua[i] for i in polos.rank(q)]),
        ("tersaring", tersaring.potongan, tersaring.search),
    )

    soal20, soal60 = (
        json.loads((DATA / nama).read_text(encoding="utf-8"))
        for nama in ("eval-questions.json", "eval-questions-extra.json")
    )
    jawab = [s for s in soal60 if s["kind"] == "jawab"]
    kumpulan = (
        ("20 soal", soal20, None),
        ("60 soal", soal60, None),
        ("jawab asli", jawab, None),
        ("jawab Jawa", jawab, "petani_jawa"),
        ("jawab typo", jawab, "singkat_typo"),
        ("jawab Inggris", jawab, "english"),
    )

    print(f"{'indeks':<10} {'kumpulan':<14} {'hit@1':>5} {'hit@5':>5} {'hit@10':>6} {'MRR':>6}  kunci terindeks")
    for nama_indeks, isi, cari in indeks:
        terindeks = {p["id"] for p in isi}
        for nama, soal, bentuk in kumpulan:
            peringkat = []
            for s in soal:
                hasil = cari(s["variants"][bentuk] if bentuk else s["question"])[:BATAS]
                peringkat.append(next((n for n, p in enumerate(hasil, 1) if p["id"] in s["gold_chunk_ids"]), None))
            satu, lima, sepuluh, mrr = ringkas(peringkat)
            ada = sum(not terindeks.isdisjoint(s["gold_chunk_ids"]) for s in soal)
            print(
                f"{nama_indeks:<10} {nama:<14} {satu:>5} {lima:>5} {sepuluh:>6} {mrr:>6.3f}  {ada}/{len(soal)}"
            )
    print(f"potongan: polos {len(semua)}, tersaring {len(tersaring.potongan)}")


if __name__ == "__main__":
    main()
