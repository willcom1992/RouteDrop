from __future__ import annotations

import os
from dataclasses import dataclass

import googlemaps

from shuttle_planner.cache import SqliteTtlCache
from shuttle_planner.google_maps import build_time_matrix_minutes, geocode_location
from shuttle_planner.models import (
    LatLng,
    PlanOutput,
    ProblemInput,
    StopOutput,
    VehicleRouteOutput,
)
from shuttle_planner.solver import SolveRequest, solve_vrptw
from shuttle_planner.time_utils import add_minutes_to_hhmm, ceil_minutes, minutes_between


@dataclass(frozen=True)
class NormalizedProblem:
    depart_time: str
    node_locations: list[LatLng]  # depot + children
    child_ids: list[str]
    child_names: list[str]
    deadlines_minutes: list[int]  # depot included
    vehicle_ids: list[str]
    vehicle_names: list[str]
    vehicle_capacities: list[int]
    time_matrix_minutes: list[list[int]] | None = None


def _normalize(problem: ProblemInput, depart_override: str | None) -> NormalizedProblem:
    depart_time = depart_override or problem.depart_time
    if not depart_time:
        raise ValueError("depart_time is required (HH:MM)")

    vehicles = [v for v in problem.vehicles if v.enabled]
    if not vehicles:
        raise ValueError("enabled vehicles is empty")

    # Locations are resolved later (google/no-google)
    depot_loc = problem.depot.location or LatLng(lat=0.0, lng=0.0)

    child_ids: list[str] = []
    child_names: list[str] = []
    child_locs: list[LatLng] = []
    deadlines: list[int] = [90]  # depot

    for c in problem.children:
        child_ids.append(c.id)
        child_names.append(c.name)
        child_locs.append(c.location or LatLng(lat=0.0, lng=0.0))
        base_deadline = 60
        if c.deadline:
            base_deadline = min(base_deadline, minutes_between(depart_time, c.deadline))
        deadlines.append(int(base_deadline))

    return NormalizedProblem(
        depart_time=depart_time,
        node_locations=[depot_loc] + child_locs,
        child_ids=child_ids,
        child_names=child_names,
        deadlines_minutes=deadlines,
        vehicle_ids=[v.id for v in vehicles],
        vehicle_names=[v.name for v in vehicles],
        vehicle_capacities=[v.capacity for v in vehicles],
        time_matrix_minutes=problem.time_matrix_minutes,
    )


def _resolve_locations_with_google(problem: ProblemInput, gmaps: googlemaps.Client, cache: SqliteTtlCache) -> list[LatLng]:
    if problem.depot.location is None:
        if not problem.depot.address:
            raise ValueError("depot.address or depot.location is required")
        depot_loc = geocode_location(gmaps, cache, problem.depot.address)
    else:
        depot_loc = problem.depot.location

    child_locs: list[LatLng] = []
    for c in problem.children:
        if c.location is not None:
            child_locs.append(c.location)
        else:
            if not c.address:
                raise ValueError(f"child {c.id}: address or location is required")
            child_locs.append(geocode_location(gmaps, cache, c.address))

    return [depot_loc] + child_locs


def _compute_matrix(problem: ProblemInput, normalized: NormalizedProblem, use_google: bool, api_key: str | None, cache: SqliteTtlCache) -> tuple[list[LatLng], list[list[int]]]:
    if use_google:
        if not api_key:
            raise ValueError("GOOGLE_MAPS_API_KEY is required unless --no-google")
        gmaps = googlemaps.Client(key=api_key)
        locs = _resolve_locations_with_google(problem, gmaps, cache)
        matrix = build_time_matrix_minutes(gmaps, cache, locs)
        return locs, matrix

    # no-google mode
    locs = normalized.node_locations
    if any((x.lat == 0.0 and x.lng == 0.0) for x in locs):
        raise ValueError("--no-google requires all locations to be provided as lat/lng")
    if normalized.time_matrix_minutes is None:
        raise ValueError("--no-google requires time_matrix_minutes in input")
    return locs, normalized.time_matrix_minutes


def _explain_infeasible(
    matrix: list[list[int]],
    normalized: NormalizedProblem,
) -> str:
    # 1) Check each child alone
    impossible_children: list[str] = []
    for i, (cid, cname) in enumerate(zip(normalized.child_ids, normalized.child_names), start=1):
        travel_to = matrix[0][i]
        deadline = normalized.deadlines_minutes[i]
        if travel_to > deadline:
            impossible_children.append(f"{cname}({cid}): デポ→自宅 {travel_to}分 > 締切 {deadline}分")

    if impossible_children:
        return "単独送迎でも締切/60分に間に合わない児童があります: " + "; ".join(impossible_children)

    # 2) Try relaxing parent deadlines (use only 60)
    relaxed_deadlines = [90] + [60 for _ in normalized.child_ids]
    relaxed = solve_vrptw(
        SolveRequest(
            time_matrix=matrix,
            deadlines_minutes=relaxed_deadlines,
            vehicle_capacities=normalized.vehicle_capacities,
        )
    )
    if relaxed.feasible:
        return "親締切を外す（60分以内のみ）と解けます。親締切が厳しすぎる可能性があります。"

    # 3) Otherwise it is likely vehicle/time constraints
    return "現在の台数/制約（60分以内・90分帰還・サービス4分）では解が見つかりません。台数増または締切緩和を検討してください。"


def plan_routes(
    problem: ProblemInput,
    use_google: bool,
    google_api_key: str | None,
    cache_db_path: str | None,
    cache_ttl_days: int | None,
) -> PlanOutput:
    depart_override = None  # handled in loader
    normalized = _normalize(problem, depart_override)

    ttl_days = cache_ttl_days or int(os.getenv("CACHE_TTL_DAYS", "14"))
    ttl_seconds = ttl_days * 24 * 60 * 60
    db_path = cache_db_path or os.getenv("CACHE_DB", ".cache/shuttle_cache.sqlite3")

    cache = SqliteTtlCache(db_path=db_path, ttl_seconds=ttl_seconds)
    cache.purge_expired()

    try:
        locs, matrix = _compute_matrix(problem, normalized, use_google, google_api_key, cache)

        res = solve_vrptw(
            SolveRequest(
                time_matrix=matrix,
                deadlines_minutes=normalized.deadlines_minutes,
                vehicle_capacities=normalized.vehicle_capacities,
                service_time_minutes=4,
                max_vehicle_time_minutes=90,
                vehicle_fixed_cost=1_000_000,
            )
        )

        if not res.feasible:
            msg = _explain_infeasible(matrix, normalized)
            return PlanOutput(status="infeasible", message=msg, debug={"nodes": len(locs)})

        # Format output
        routes: list[VehicleRouteOutput] = []

        for route_idx, node_route in enumerate(res.routes):
            stops: list[StopOutput] = []
            t = 0
            prev = 0
            for node in node_route:
                t += matrix[prev][node]
                # arrival at node
                rounded = ceil_minutes(t, 5)
                eta = add_minutes_to_hhmm(normalized.depart_time, rounded)
                child_index = node - 1
                stops.append(
                    StopOutput(
                        child_id=normalized.child_ids[child_index],
                        child_name=normalized.child_names[child_index],
                        eta=eta,
                        eta_minutes_from_depart=rounded,
                    )
                )
                t += 4  # service time
                prev = node

            # return to depot
            t += matrix[prev][0]
            ret_rounded = ceil_minutes(t, 5)
            ret_eta = add_minutes_to_hhmm(normalized.depart_time, ret_rounded)

            # pick vehicle labels (same ordering as enabled vehicles)
            v = res.vehicle_indices[route_idx] if route_idx < len(res.vehicle_indices) else route_idx
            vehicle_id = normalized.vehicle_ids[v] if v < len(normalized.vehicle_ids) else f"v{v}"
            vehicle_name = normalized.vehicle_names[v] if v < len(normalized.vehicle_names) else vehicle_id

            routes.append(
                VehicleRouteOutput(
                    vehicle_id=vehicle_id,
                    vehicle_name=vehicle_name,
                    stops=stops,
                    return_eta=ret_eta,
                    return_eta_minutes_from_depart=ret_rounded,
                )
            )

        return PlanOutput(
            status="ok",
            routes=routes,
            vehicles_used=len(routes),
            total_travel_minutes=res.total_travel_minutes,
            debug={"nodes": len(locs)},
        )

    except Exception as e:  # pragma: no cover
        return PlanOutput(status="error", message=str(e))
