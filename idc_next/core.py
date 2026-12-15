"""Independent IDC laboratory. No production identity or form writes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from time import monotonic
from typing import Callable


class State(str, Enum):
    READY = "listo"
    CONSENT = "esperando autorización"
    COMPLETE = "simulación completada"
    DENIED = "autorización rechazada"
    EXPIRED = "sesión vencida"


@dataclass(frozen=True)
class DemoIdentity:
    nombre: str = "PERSONA DE PRUEBA"
    apellidos: str = "FICTICIA DEMOSTRACIÓN"
    cedula: str = "DEMO-001"
    nacimiento: date = date(1990, 1, 1)
    vencimiento: date = date(2099, 12, 31)

    def fields(self, today: date) -> dict[str, str]:
        age = today.year - self.nacimiento.year - (
            (today.month, today.day) < (self.nacimiento.month, self.nacimiento.day)
        )
        return {
            "Nombre": self.nombre,
            "Apellidos": self.apellidos,
            "Cedula": self.cedula,
            "Fecha de Nacimiento": self.nacimiento.strftime("%d/%m/%Y"),
            "Fecha de Expiracion": self.vencimiento.strftime("%d/%m/%Y"),
            "Mayor de edad": "Sí" if age >= 18 else "No",
        }


class DemoSession:
    """Single-use simulation; no external input or real holder data."""

    def __init__(self, clock: Callable[[], float] = monotonic):
        self.clock = clock
        self.state = State.READY
        self.deadline = 0.0
        self.fields: dict[str, str] = {}

    def start(self) -> None:
        if self.state is State.CONSENT:
            raise RuntimeError("Ya existe una solicitud pendiente.")
        self.fields = {}
        self.state = State.CONSENT
        self.deadline = self.clock() + 30.0

    def expire(self) -> None:
        if self.state is State.CONSENT and self.clock() >= self.deadline:
            self.fields = {}
            self.state = State.EXPIRED

    def decide(self, approved: bool) -> None:
        self.expire()
        if self.state is not State.CONSENT:
            raise RuntimeError("No hay una solicitud activa.")
        if approved is True:
            self.fields = DemoIdentity().fields(date.today())
            self.state = State.COMPLETE
        else:
            self.fields = {}
            self.state = State.DENIED

    def reset(self) -> None:
        self.fields = {}
        self.state = State.READY
        self.deadline = 0.0

    def report(self) -> dict[str, object]:
        self.expire()
        return {
            "source": "fictional_demo_only",
            "state": self.state.value,
            "verified_identity": False,
            "production_write_allowed": False,
            "fields": dict(self.fields),
        }


def official_readiness() -> dict[str, object]:
    # No self-declared configuration can enable real identity disclosure.
    return {
        "official_provider_connected": False,
        "official_profile_confirmed": False,
        "reader_auth_requirements_confirmed": False,
        "issuer_trust_material_confirmed": False,
        "direct_idc_reading_available": False,
        "production_write_allowed": False,
        "status": "official_interoperability_pending",
    }
