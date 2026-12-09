"""Pydantic v2 validation schemas for THERMOSENSE IoT Backend API."""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


CtrlModeType = Literal[
    "HYSTERESIS",
    "SINGLE_THR",
    "MANUAL",
    "MANUAL_ON",
    "MANUAL_OFF",
    "FAULT_LOCKED",
    "AUTO_FLOOD_GUARD",
]


class TelemetryIn(BaseModel):
    """Schema validasi telemetri IoT dari ESP32 / Edge Gateway (Tabel 3.1)."""

    device_id: str = Field(
        default="esp32-kopi-gh01",
        min_length=3,
        max_length=64,
        description="Identitas unik perangkat IoT (ESP32)",
        examples=["esp32-kopi-gh01"],
    )
    seq: int = Field(
        default=1,
        ge=1,
        description="Nomor urut paket telemetri (>= 1)",
        examples=[1],
    )
    adc_raw: int = Field(
        default=2325,
        ge=0,
        le=4095,
        description="Nilai mentah ADC1 12-bit ESP32 (0 - 4095)",
        examples=[2325],
    )
    soil_mv_avg: int = Field(
        default=1875,
        ge=0,
        le=3300,
        description="Tegangan terfilter sensor tanah dalam milivolt (0 - 3300 mV)",
        examples=[1875],
    )
    soil_pct: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Kelembapan tanah terkalibrasi (0.0 - 100.0 %)",
        examples=[42.5],
    )
    temp_c: float = Field(
        ...,
        ge=-40.0,
        le=85.0,
        description="Suhu udara sensor DHT22 (-40.0 s.d. 85.0 C)",
        examples=[31.5],
    )
    air_hum_pct: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Kelembapan relatif udara DHT22 (0.0 - 100.0 %)",
        examples=[68.0],
    )
    pump_on: bool = Field(
        default=False,
        description="Status relai pompa irigasi (true = ON, false = OFF)",
        examples=[False],
    )
    relay_switches: int = Field(
        default=0,
        ge=0,
        description="Akumulasi jumlah perpindahan status relai",
        examples=[1],
    )
    fan_pwm_pct: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="Duty cycle kipas pendingin LEDC PWM (0.0 - 100.0 %)",
        examples=[35.0],
    )
    ctrl_mode: CtrlModeType = Field(
        default="HYSTERESIS",
        description="Mode kendali aktif pada mikrokontroler",
        examples=["HYSTERESIS"],
    )
    fault: str = Field(
        default="NONE",
        min_length=1,
        max_length=64,
        description="Status gangguan / proteksi aktif",
        examples=["NONE"],
    )

    @field_validator("device_id", "fault")
    @classmethod
    def not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field string tidak boleh kosong atau hanya spasi.")
        return stripped


class TelemetryRecord(TelemetryIn):
    """Payload telemetri tersimpan lengkap dengan timestamp server."""

    id: int
    received_at: datetime


class AutoFloodGuardStatus(BaseModel):
    """Status fitur pengaman C6 Auto-Flood Guard."""

    enabled: bool = True
    is_locked: bool = False
    threshold_pct: float = 80.0
    recovery_pct: float = 70.0
    trigger_count: int = 0
    blocked_manual_on_count: int = 0
    last_triggered_at: Optional[datetime] = None
    reason: str = "Normal - Kelembapan tanah dalam batas aman"


class TelemetryOut(BaseModel):
    """Respons HTTP 201 Created setelah telemetri diterima dan diproses."""

    status: str = "created"
    id: int
    received_at: datetime
    data: TelemetryIn
    auto_flood_guard_triggered: bool = False
    recommended_pump_on: bool
    guard_message: Optional[str] = None


class PumpCommandIn(BaseModel):
    """Payload REST untuk kendali pompa manual."""

    device_id: str = Field(default="esp32-kopi-gh01", min_length=3, max_length=64)
    pump_on: bool
    source: str = Field(default="SWAGGER_REST", min_length=1, max_length=32)


class MetricSummary(BaseModel):
    """Ringkasan statistik Min/Max/Avg/Latest per parameter sensor."""

    min: Optional[float] = None
    max: Optional[float] = None
    avg: Optional[float] = None
    latest: Optional[float] = None


class StatsOut(BaseModel):
    """Respons endpoint C6 GET /api/v1/stats."""

    service: str = "THERMOSENSE FastAPI Backend"
    uptime_seconds: float
    total_telemetry_received: int
    active_ws_dashboards: int
    active_ws_devices: int
    ws_push_sent: int
    ws_ack_received: int
    soil_pct_stats: MetricSummary
    temp_c_stats: MetricSummary
    air_hum_pct_stats: MetricSummary
    current_pump_on: bool
    current_ctrl_mode: str
    current_fault: str
    total_relay_switches: int
    auto_flood_guard: AutoFloodGuardStatus
