from __future__ import annotations

from dataclasses import dataclass

from ortools.constraint_solver import pywrapcp, routing_enums_pb2


@dataclass(frozen=True)
class SolveRequest:
    time_matrix: list[list[int]]
    deadlines_minutes: list[int]  # per node, including depot at index 0
    vehicle_capacities: list[int]
    service_time_minutes: int = 4
    max_vehicle_time_minutes: int = 90
    vehicle_fixed_cost: int = 1_000_000


@dataclass(frozen=True)
class SolveResult:
    feasible: bool
    vehicle_indices: list[int]
    routes: list[list[int]]  # each route is list of node indices in visit order (excluding depot at ends)
    route_end_times: list[int]
    total_travel_minutes: int | None = None


def solve_vrptw(req: SolveRequest) -> SolveResult:
    n = len(req.time_matrix)
    if n == 0:
        return SolveResult(feasible=True, vehicle_indices=[], routes=[], route_end_times=[], total_travel_minutes=0)

    num_vehicles = len(req.vehicle_capacities)
    manager = pywrapcp.RoutingIndexManager(n, num_vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)

    def transit_cb(from_index: int, to_index: int) -> int:
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        travel = req.time_matrix[from_node][to_node]
        service = req.service_time_minutes if from_node != 0 else 0
        return travel + service

    transit_idx = routing.RegisterTransitCallback(transit_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_idx)

    # Capacity (each child demand=1)
    def demand_cb(from_index: int) -> int:
        node = manager.IndexToNode(from_index)
        return 0 if node == 0 else 1

    demand_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    routing.AddDimensionWithVehicleCapacity(
        demand_idx,
        0,
        req.vehicle_capacities,
        True,
        "Capacity",
    )

    # Time dimension
    routing.AddDimension(
        transit_idx,
        0,
        req.max_vehicle_time_minutes,
        True,
        "Time",
    )
    time_dim = routing.GetDimensionOrDie("Time")

    # Time windows: depot [0, max], child [0, deadline]
    for node in range(n):
        index = manager.NodeToIndex(node)
        if node == 0:
            time_dim.CumulVar(index).SetRange(0, req.max_vehicle_time_minutes)
        else:
            deadline = int(req.deadlines_minutes[node])
            time_dim.CumulVar(index).SetRange(0, min(deadline, req.max_vehicle_time_minutes))

    # Vehicle end must be <= max_vehicle_time_minutes (return to depot)
    for v in range(num_vehicles):
        end_index = routing.End(v)
        time_dim.CumulVar(end_index).SetRange(0, req.max_vehicle_time_minutes)

    # Fixed cost to minimize vehicles
    for v in range(num_vehicles):
        routing.SetFixedCostOfVehicle(req.vehicle_fixed_cost, v)

    search_params = pywrapcp.DefaultRoutingSearchParameters()
    search_params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search_params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search_params.time_limit.FromSeconds(10)

    solution = routing.SolveWithParameters(search_params)
    if solution is None:
        return SolveResult(feasible=False, vehicle_indices=[], routes=[], route_end_times=[])

    vehicle_indices: list[int] = []
    routes: list[list[int]] = []
    route_end_times: list[int] = []

    total_cost = 0
    for v in range(num_vehicles):
        index = routing.Start(v)
        route: list[int] = []
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            next_index = solution.Value(routing.NextVar(index))
            next_node = manager.IndexToNode(next_index)
            if node != 0:
                route.append(node)
            total_cost += req.time_matrix[node][next_node]
            index = next_index

        end_time = solution.Value(time_dim.CumulVar(routing.End(v)))
        if route:
            vehicle_indices.append(v)
            routes.append(route)
            route_end_times.append(int(end_time))

    return SolveResult(
        feasible=True,
        vehicle_indices=vehicle_indices,
        routes=routes,
        route_end_times=route_end_times,
        total_travel_minutes=int(total_cost),
    )
