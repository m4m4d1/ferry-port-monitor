"""Data model for port observations (queue counts and weather)."""
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from .config import PORT_IDS


class ObservationIn(BaseModel):
    """Vehicles waiting at a port, by category, with the weather on the crossing if known.

    Sent by a port's gate system, a queue camera or an operator at the ticket booth.
    """

    port_id: str
    timestamp: datetime | None = Field(None, description="Observation time; defaults to now (UTC)")
    queue_car: int = Field(..., ge=0, le=50_000, description="Cars waiting")
    queue_truck: int = Field(..., ge=0, le=50_000, description="Trucks and buses waiting")
    queue_motorcycle: int = Field(..., ge=0, le=100_000, description="Motorcycles waiting")
    wave: float | None = Field(None, ge=0, le=15, description="Significant wave height on the crossing, m")
    wind: float | None = Field(None, ge=0, le=120, description="Wind speed, knots")
    suspended: bool | None = Field(None, description="Sailing suspended by the harbourmaster; "
                                                      "defaults to the wave and wind limits")

    @field_validator("port_id")
    @classmethod
    def known_port(cls, v: str) -> str:
        if v not in PORT_IDS:
            raise ValueError(f"unknown port '{v}'")
        return v


class Observation(ObservationIn):
    timestamp: datetime
