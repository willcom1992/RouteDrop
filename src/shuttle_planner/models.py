from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LatLng(BaseModel):
    lat: float
    lng: float


class Depot(BaseModel):
    address: str | None = None
    location: LatLng | None = None


class Child(BaseModel):
    id: str
    name: str
    address: str | None = None
    location: LatLng | None = None
    deadline: str | None = None  # HH:MM (same day as depart_time)


class Vehicle(BaseModel):
    id: str
    name: str
    capacity: int = 4
    enabled: bool = True


class ProblemInput(BaseModel):
    depart_time: str | None = None
    depot: Depot
    children: list[Child] = Field(default_factory=list)
    vehicles: list[Vehicle] = Field(default_factory=list)

    # Optional advanced mode: provide time matrix directly (minutes)
    time_matrix_minutes: list[list[int]] | None = None


class StopOutput(BaseModel):
    child_id: str
    child_name: str
    eta: str  # HH:MM rounded up to 5 min
    eta_minutes_from_depart: int


class VehicleRouteOutput(BaseModel):
    vehicle_id: str
    vehicle_name: str
    stops: list[StopOutput]
    return_eta: str
    return_eta_minutes_from_depart: int


class PlanOutput(BaseModel):
    status: Literal["ok", "infeasible", "error"]
    message: str | None = None
    routes: list[VehicleRouteOutput] = Field(default_factory=list)
    vehicles_used: int = 0
    total_travel_minutes: int | None = None
    debug: dict | None = None
