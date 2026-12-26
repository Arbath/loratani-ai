from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict


# Petani boleh hanya mengukur pH. Backend mewajibkan angkanya, jadi yang tidak diukur dikirim 0:
# kelembapan 0% dan suhu 0 derajat tidak terjadi di sawah, dan alat yang belum menancap juga menunjukkan 0.
Terukur = Annotated[float | None, AfterValidator(lambda nilai: nilai or None)]


class Coordinate(BaseModel):
    lat: float
    lng: float


class Condition(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    zone_id: UUID
    input_date: date
    coordinate: Coordinate
    humidity: Terukur = None
    temperature: Terukur = None
    ph: float
    nitrogen: Terukur = None
    fosfor: Terukur = None
    kalium: Terukur = None
    phase: Literal["vegetatif", "generatif", "pemasakan"]
    leaf_color: str
    leaf_condition: list[str]
    notes: str | None = None
    variety: str | None = None
    wide_m2: float | None = None
    umur_tanaman: int | None = None
    provinsi: str | None = None
    kabupaten: str | None = None
    kecamatan: str | None = None
    desa: str | None = None
