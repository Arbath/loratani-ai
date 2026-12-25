from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Coordinate(BaseModel):
    lat: float
    lng: float


class Condition(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: UUID
    zone_id: UUID
    input_date: date
    coordinate: Coordinate
    humidity: float
    temperature: float
    ph: float
    nitrogen: float
    fosfor: float
    kalium: float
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
