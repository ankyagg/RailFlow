import os
import sys
import math
from difflib import SequenceMatcher

import networkx as nx
import pandas as pd


# ============================================================
# CONFIG
# ============================================================

BASE_DIR = r"C:\Users\Aniket Walanj\Desktop\Maharashtra_railway network GPT"

# USE THIS GRAPHML:
# It is the 811-node / 788-edge physical station graph with
# corridor IDs already mapped onto physical edges.
GRAPH_FILE_CANDIDATES = [
    os.path.join(
       
        "railway_graph_railflow_corridor_repaired.graphml"
    ),
]

NODES_FILE_CANDIDATES = [
    os.path.join(BASE_DIR, "railway_nodes.csv"),
    os.path.join(BASE_DIR, "railway_nodes.csv"),
]

EDGES_FILE_CANDIDATES = [
    os.path.join(BASE_DIR, "railway_edges.csv"),
    os.path.join(BASE_DIR, "railway_edges.csv"),
]

STATION_VALIDATION_CANDIDATES = [
    os.path.join(BASE_DIR, "station_validation.csv"),
    os.path.join(BASE_DIR, "station_validation.csv"),
]

CORRIDOR_CSV_CANDIDATES = [
    os.path.join(
        BASE_DIR,
        "corridors_maharashtra_with_locals.csv"
    ),
    os.path.join(
        BASE_DIR,
        "corridors_maharashtra_with_locals.csv"
    ),
    os.path.join(
        BASE_DIR,
        "corridors_maharashtra_with_locals.csv"
    ),
]

CORRIDOR_PATH_CANDIDATES = [
    os.path.join(
        BASE_DIR,
        "railflow_corridors/corridor_physical_paths.csv"
    ),
]

CORRIDOR_QA_CANDIDATES = [
    os.path.join(
        BASE_DIR,
        "railflow_corridors/corridor_mapping_qa.csv"
    ),
    os.path.join(
        BASE_DIR,
        "railflow_corridors/corridor_mapping_qa.csv"
    ),
]


# ============================================================
# FILE HELPERS
# ============================================================

def first_existing(paths):
    for path in paths:
        if os.path.exists(path):
            return path
    return None


def require_file(paths, label):
    path = first_existing(paths)

    if path is None:
        print()
        print(f"ERROR: {label} was not found.")
        print("Checked:")

        for candidate in paths:
            print(f"  {candidate}")

        sys.exit(1)

    return path


# ============================================================
# NORMALIZATION
# ============================================================

def normalize(text):
    text = str(text).strip().upper()

    replacements = [
        ("RAILWAY STATION", ""),
        ("RAILWAY", ""),
        ("JUNCTION", "JN"),
        ("STATION", ""),
        (".", ""),
        ("-", " "),
        ("'", ""),
        ("(", " "),
        (")", " "),
    ]

    for old, new in replacements:
        text = text.replace(old, new)

    return " ".join(text.split())


def compact_normalize(text):
    return normalize(text).replace(" ", "")


# ============================================================
# GRAPH / DATA LOAD
# ============================================================

print("=" * 75)
print("RAILFLOW - DATA INTEGRATED ROUTING ENGINE")
print("=" * 75)

GRAPH_FILE = require_file(
    GRAPH_FILE_CANDIDATES,
    "Railway GraphML"
)

NODES_FILE = require_file(
    NODES_FILE_CANDIDATES,
    "railway_nodes.csv"
)

EDGES_FILE = require_file(
    EDGES_FILE_CANDIDATES,
    "railway_edges.csv"
)

VALIDATION_FILE = require_file(
    STATION_VALIDATION_CANDIDATES,
    "station_validation.csv"
)

CORRIDOR_FILE = require_file(
    CORRIDOR_CSV_CANDIDATES,
    "corridors CSV"
)

PATH_FILE = require_file(
    CORRIDOR_PATH_CANDIDATES,
    "corridor_physical_paths.csv"
)

QA_FILE = require_file(
    CORRIDOR_QA_CANDIDATES,
    "corridor_mapping_qa.csv"
)

print()
print("INPUT FILES")
print("-" * 75)

print(f"GraphML               : {os.path.basename(GRAPH_FILE)}")
print(f"Nodes CSV             : {os.path.basename(NODES_FILE)}")
print(f"Edges CSV             : {os.path.basename(EDGES_FILE)}")
print(f"Station validation    : {os.path.basename(VALIDATION_FILE)}")
print(f"Corridors CSV         : {os.path.basename(CORRIDOR_FILE)}")
print(f"Physical corridor map : {os.path.basename(PATH_FILE)}")
print(f"Corridor QA           : {os.path.basename(QA_FILE)}")


print()
print("Loading graph...")

try:
    G = nx.read_graphml(GRAPH_FILE)
except Exception as e:
    print("Could not load GraphML:")
    print(e)
    sys.exit(1)

print(
    f"Graph nodes : {G.number_of_nodes()}"
)

print(
    f"Graph edges : {G.number_of_edges()}"
)


# ============================================================
# LOAD CSV DATASETS
# ============================================================

print()
print("Loading CSV datasets...")

nodes_df = pd.read_csv(
    NODES_FILE
)

edges_df = pd.read_csv(
    EDGES_FILE
)

validation_df = pd.read_csv(
    VALIDATION_FILE
)

corridors_df = pd.read_csv(
    CORRIDOR_FILE
)

paths_df = pd.read_csv(
    PATH_FILE
)

qa_df = pd.read_csv(
    QA_FILE
)

print(
    f"railway_nodes rows       : {len(nodes_df)}"
)

print(
    f"railway_edges rows       : {len(edges_df)}"
)

print(
    f"station_validation rows  : {len(validation_df)}"
)

print(
    f"corridor rows             : {len(corridors_df)}"
)

print(
    f"mapped corridor paths     : {len(paths_df)}"
)

print(
    f"corridor QA rows          : {len(qa_df)}"
)


# ============================================================
# CORRIDOR AGGREGATION
# ============================================================
#
# The corridor CSV has one row per operating day.
# We reduce it to one infrastructure/service record per
# corridor without inventing values.
# ============================================================

CORRIDOR_FIELDS = [
    "zone_code",
    "zone_name",
    "division",
    "to_zone_code",
    "to_division",
    "is_bidirectional",
    "number_of_tracks",
    "track_type",
    "electrification",
    "max_speed_kmph",
    "infrastructure_data_source",
]


def first_valid(series):
    for value in series:
        if pd.isna(value):
            continue

        text = str(value).strip()

        if text:
            return value

    return None


corridor_meta = {}

if "corridor_id" in corridors_df.columns:

    for corridor_id, group in corridors_df.groupby(
        "corridor_id"
    ):

        record = {}

        for field in CORRIDOR_FIELDS:

            if field not in group.columns:
                continue

            record[field] = first_valid(
                group[field]
            )

        # Keep train counts as meaningful aggregates.
        for field in [
            "forward_train_count",
            "reverse_train_count",
            "total_train_count",
        ]:

            if field not in group.columns:
                continue

            numeric = pd.to_numeric(
                group[field],
                errors="coerce"
            ).dropna()

            if len(numeric):
                record[field] = float(
                    numeric.max()
                )

        # Keep all operating days actually represented.
        if "day_of_week" in group.columns:

            days = []

            for value in group[
                "day_of_week"
            ].dropna().unique():

                value = str(value).strip()

                if value:
                    days.append(value)

            record[
                "operating_days"
            ] = ", ".join(
                sorted(days)
            )

        # Corridor endpoint information.
        for field in [
            "from_station_code",
            "from_station_name",
            "to_station_code",
            "to_station_name",
            "length_km",
        ]:

            if field in group.columns:

                record[field] = first_valid(
                    group[field]
                )

        corridor_meta[
            str(corridor_id)
        ] = record


print(
    f"Unique corridor records : "
    f"{len(corridor_meta)}"
)


# ============================================================
# PHYSICAL CORRIDOR PATH INDEX
# ============================================================

path_index = {}

for _, row in paths_df.iterrows():

    corridor_id = str(
        row.get("corridor_id", "")
    ).strip()

    physical_node_path = str(
        row.get(
            "physical_node_path",
            ""
        )
    ).strip()

    if (
        not corridor_id
        or
        not physical_node_path
        or
        physical_node_path.lower()
        == "nan"
    ):
        continue

    nodes = [
        x.strip()
        for x in physical_node_path.split(
            "->"
        )
        if x.strip()
    ]

    if len(nodes) >= 2:

        path_index[
            corridor_id
        ] = nodes


print(
    f"Usable physical corridor mappings : "
    f"{len(path_index)}"
)


# ============================================================
# EDGE -> CORRIDOR INDEX
# ============================================================

edge_corridors = {}


def add_edge_corridor(
    u,
    v,
    corridor_id
):

    key = (
        str(u),
        str(v)
    )

    edge_corridors.setdefault(
        key,
        []
    ).append(
        corridor_id
    )


# ------------------------------------------------------------
# Use the generated physical corridor paths.
# This is the correct place where corridor-level metadata
# becomes attached to actual station-to-station edges.
# ------------------------------------------------------------

for corridor_id, node_path in path_index.items():

    meta = corridor_meta.get(
        corridor_id
    )

    if meta is None:
        continue

    for u, v in zip(
        node_path[:-1],
        node_path[1:]
    ):

        if not G.has_edge(
            u,
            v
        ):
            continue

        add_edge_corridor(
            u,
            v,
            corridor_id
        )

        bidirectional = meta.get(
            "is_bidirectional"
        )

        if str(
            bidirectional
        ).strip().lower() in (
            "true",
            "1",
            "yes"
        ):

            if G.has_edge(
                v,
                u
            ):

                add_edge_corridor(
                    v,
                    u,
                    corridor_id
                )


# ------------------------------------------------------------
# Also use corridor_ids already stored in the mapped GraphML.
# ------------------------------------------------------------

for u, v, data in G.edges(
    data=True
):

    value = data.get(
        "corridor_ids"
    )

    if value is None:
        continue

    for corridor_id in str(
        value
    ).split(","):

        corridor_id = corridor_id.strip()

        if corridor_id:

            edge_corridors.setdefault(
                (
                    str(u),
                    str(v)
                ),
                []
            ).append(
                corridor_id
            )


# De-duplicate corridor IDs.
for key in list(
    edge_corridors.keys()
):

    edge_corridors[key] = list(
        dict.fromkeys(
            edge_corridors[key]
        )
    )


# ============================================================
# ENRICH GRAPH EDGES
# ============================================================

print()
print(
    "Enriching physical edges with corridor metadata..."
)

enriched_edges = 0

for u, v, data in G.edges(
    data=True
):

    ids = edge_corridors.get(
        (
            str(u),
            str(v)
        ),
        []
    )

    if not ids:
        continue

    records = [
        corridor_meta[cid]
        for cid in ids
        if cid in corridor_meta
    ]

    if not records:
        continue

    enriched_edges += 1

    data[
        "corridor_ids"
    ] = ",".join(ids)

    data[
        "corridor_count"
    ] = len(ids)

    # --------------------------------------------------------
    # Numeric infrastructure values
    # --------------------------------------------------------

    for field in [
        "number_of_tracks",
        "max_speed_kmph",
        "forward_train_count",
        "reverse_train_count",
        "total_train_count",
    ]:

        values = []

        for record in records:

            value = record.get(
                field
            )

            if value is None:
                continue

            try:
                values.append(
                    float(value)
                )
            except:
                pass

        if values:

            if field in (
                "number_of_tracks",
                "max_speed_kmph",
            ):

                # For overlapping corridor records, use
                # the most restrictive infrastructure value.
                data[field] = min(
                    values
                )

            else:

                # Train counts are corridor-level information.
                # Keep the maximum mapped corridor value so that
                # it is not falsely summed across overlapping paths.
                data[field] = max(
                    values
                )

    # --------------------------------------------------------
    # Categorical values
    # --------------------------------------------------------

    for field in [
        "track_type",
        "electrification",
        "zone_code",
        "division",
        "to_zone_code",
        "to_division",
        "operating_days",
        "infrastructure_data_source",
    ]:

        values = []

        for record in records:

            value = record.get(
                field
            )

            if value is None:
                continue

            text = str(value).strip()

            if (
                text
                and
                text.lower()
                != "nan"
            ):

                values.append(text)

        if values:

            data[field] = " | ".join(
                list(
                    dict.fromkeys(values)
                )
            )

    data[
        "corridor_metadata_source"
    ] = "corridors CSV + corridor_physical_paths.csv"


print(
    f"Physical edges with corridor metadata : "
    f"{enriched_edges}"
)


# ============================================================
# EDGE CSV OVERLAY
# ============================================================
#
# railway_edges(3).csv contains physical edge information,
# especially number_of_tracks. Use it where its station IDs
# match the graph IDs.
# ============================================================

edge_csv_index = {}

for _, row in edges_df.iterrows():

    source = str(
        row.get(
            "source_station_id",
            ""
        )
    ).strip()

    target = str(
        row.get(
            "target_station_id",
            ""
        )
    ).strip()

    if not source or not target:
        continue

    edge_csv_index[
        (
            source,
            target
        )
    ] = row.to_dict()


edge_csv_matches = 0

for u, v, data in G.edges(
    data=True
):

    record = edge_csv_index.get(
        (
            str(u),
            str(v)
        )
    )

    if record is None:

        record = edge_csv_index.get(
            (
                str(v),
                str(u)
            )
        )

    if record is None:
        continue

    edge_csv_matches += 1

    csv_tracks = record.get(
        "number_of_tracks"
    )

    if not pd.isna(
        csv_tracks
    ):

        try:

            data[
                "number_of_tracks"
            ] = int(
                float(
                    csv_tracks
                )
            )

        except:
            pass


print(
    f"Physical edges matched to railway_edges.csv : "
    f"{edge_csv_matches}"
)


# ============================================================
# STATION VALIDATION INDEX
# ============================================================

validation_index = {}

for _, row in validation_df.iterrows():

    name = normalize(
        row.get(
            "station_name",
            ""
        )
    )

    if name:

        validation_index[
            name
        ] = row.to_dict()


# ============================================================
# STATION INDEXES FROM GRAPH
# ============================================================

code_index = {}
name_index = {}
compact_index = {}

for node, data in G.nodes(
    data=True
):

    code = str(
        data.get(
            "station_code",
            ""
        )
    ).strip()

    name = str(
        data.get(
            "station_name",
            ""
        )
    ).strip()

    if code and code.lower() != "nan":

        code_index.setdefault(
            code.upper(),
            []
        ).append(
            node
        )

    if name and name.lower() != "nan":

        normalized = normalize(
            name
        )

        compact = compact_normalize(
            name
        )

        name_index.setdefault(
            normalized,
            []
        ).append(
            node
        )

        compact_index.setdefault(
            compact,
            []
        ).append(
            node
        )


def station_display(node):

    data = G.nodes[
        node
    ]

    name = str(
        data.get(
            "station_name",
            ""
        )
    ).strip()

    code = str(
        data.get(
            "station_code",
            ""
        )
    ).strip()

    if (
        name
        and
        code
        and
        name.lower() != "nan"
        and
        code.lower() != "nan"
    ):

        return (
            f"{name} ({code})"
        )

    if name and name.lower() != "nan":
        return name

    if code and code.lower() != "nan":
        return code

    return str(node)


def find_station(query):

    query = query.strip()

    if not query:
        return None

    # Exact code
    code = query.upper()

    if code in code_index:
        return code_index[
            code
        ][0]

    # Exact name
    normalized = normalize(
        query
    )

    if normalized in name_index:
        return name_index[
            normalized
        ][0]

    # Partial
    matches = []

    for name, nodes in name_index.items():

        if (
            normalized in name
            or
            name in normalized
        ):

            for node in nodes:

                score = SequenceMatcher(
                    None,
                    normalized,
                    name
                ).ratio()

                matches.append(
                    (
                        score,
                        node
                    )
                )

    # Fuzzy compact
    compact = compact_normalize(
        query
    )

    for name, nodes in compact_index.items():

        score = SequenceMatcher(
            None,
            compact,
            name
        ).ratio()

        if score >= 0.82:

            for node in nodes:

                matches.append(
                    (
                        score,
                        node
                    )
                )

    if matches:

        matches.sort(
            reverse=True,
            key=lambda x: x[0]
        )

        # Require a meaningful lead over the second candidate.
        best_score, best_node = matches[0]

        if (
            len(matches) == 1
            or
            best_score
            -
            matches[1][0]
            >= 0.03
        ):

            if best_score < 1.0:

                print(
                    f"Using station match: "
                    f"{station_display(best_node)} "
                    f"({best_score:.0%})"
                )

            return best_node

    return None


# ============================================================
# HAVERSINE
# ============================================================

def haversine(
    lat1,
    lon1,
    lat2,
    lon2
):

    R = 6371.0

    lat1 = math.radians(
        lat1
    )

    lon1 = math.radians(
        lon1
    )

    lat2 = math.radians(
        lat2
    )

    lon2 = math.radians(
        lon2
    )

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(
            dlat / 2
        ) ** 2
        +
        math.cos(lat1)
        *
        math.cos(lat2)
        *
        math.sin(
            dlon / 2
        ) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return R * c


# ============================================================
# CONSTRAINT PROFILE
# ============================================================

def get_profile():

    print()
    print("=" * 75)
    print("TRAIN / ROUTING CONSTRAINTS")
    print("=" * 75)

    print(
        "\nThese constraints are applied from available "
        "CSV/graph data. Missing data is NOT invented."
    )

    print()
    print("1 = Mainline / Intercity")
    print("2 = Suburban")

    while True:

        service = input(
            "\nService type [1/2, default 1]: "
        ).strip()

        if service in (
            "",
            "1"
        ):

            service_type = "MAINLINE"
            break

        if service == "2":

            service_type = "SUBURBAN"
            break

        print(
            "Enter 1 or 2."
        )

    while True:

        speed = input(
            "Train maximum speed km/h "
            "[default 130]: "
        ).strip()

        if not speed:

            train_speed = 130.0
            break

        try:

            train_speed = float(
                speed
            )

            if train_speed > 0:
                break

        except:
            pass

        print(
            "Enter a positive number."
        )

    while True:

        tracks = input(
            "Minimum available tracks required "
            "[default 1]: "
        ).strip()

        if not tracks:

            minimum_tracks = 1
            break

        try:

            minimum_tracks = int(
                tracks
            )

            if minimum_tracks >= 1:
                break

        except:
            pass

        print(
            "Enter an integer >= 1."
        )

    while True:

        electric = input(
            "Train requires electrification? "
            "[Y/n]: "
        ).strip().lower()

        if electric in (
            "",
            "y",
            "yes"
        ):

            requires_electric = True
            break

        if electric in (
            "n",
            "no"
        ):

            requires_electric = False
            break

        print(
            "Enter y or n."
        )

    return {
        "service_type": service_type,
        "train_speed": train_speed,
        "minimum_tracks": minimum_tracks,
        "requires_electric": requires_electric
    }


# ============================================================
# EDGE FEASIBILITY
# ============================================================

def edge_feasibility(
    data,
    profile
):

    reasons = []

    # --------------------------------------------------------
    # Block state
    # --------------------------------------------------------

    blocked = data.get(
        "blocked"
    )

    if blocked is not None:

        if str(
            blocked
        ).strip().lower() in (
            "true",
            "yes",
            "1"
        ):

            reasons.append(
                "edge is blocked"
            )

    # --------------------------------------------------------
    # Track count
    # --------------------------------------------------------

    tracks = data.get(
        "number_of_tracks"
    )

    if tracks is not None:

        try:

            if float(tracks) < profile[
                "minimum_tracks"
            ]:

                reasons.append(
                    "insufficient tracks"
                )

        except:
            pass

    # --------------------------------------------------------
    # Electrification
    # --------------------------------------------------------

    if profile[
        "requires_electric"
    ]:

        electrification = str(
            data.get(
                "electrification",
                ""
            )
        ).strip().lower()

        if electrification in (
            "non_electrified",
            "non electrified",
            "none",
            "diesel",
            "unwired"
        ):

            reasons.append(
                "not electrified"
            )

    # --------------------------------------------------------
    # Physical distance
    # --------------------------------------------------------

    try:

        distance = float(
            data.get(
                "distance_km",
                0
            )
        )

        if distance <= 0:
            reasons.append(
                "invalid distance"
            )

    except:

        reasons.append(
            "missing distance"
        )

    return (
        len(reasons) == 0,
        reasons
    )


# ============================================================
# ROUTING COST
# ============================================================
#
# No route-specific hardcoded penalty.
#
# The cost is estimated running time from the actual
# edge distance and maximum speed available in the data.
#
# Corridor train count is reported, but is NOT converted into
# a fake congestion penalty because the available CSV does not
# provide section capacity/utilization.
# ============================================================

def edge_cost(
    data,
    profile
):

    feasible, _ = edge_feasibility(
        data,
        profile
    )

    if not feasible:
        return None

    try:

        distance = float(
            data[
                "distance_km"
            ]
        )

    except:

        return None

    try:

        speed = float(
            data.get(
                "max_speed_kmph"
            )
        )

    except:

        speed = None

    if (
        speed is None
        or
        speed <= 0
    ):

        speed = profile[
            "train_speed"
        ]

    else:

        speed = min(
            speed,
            profile[
                "train_speed"
            ]
        )

    return (
        distance
        /
        speed
    )


# ============================================================
# TIME HEURISTIC
# ============================================================

def time_heuristic(
    graph,
    profile,
    node1,
    node2
):

    d1 = G.nodes[node1]
    d2 = G.nodes[node2]

    try:

        lat1 = float(
            d1.get(
                "latitude"
            )
        )

        lon1 = float(
            d1.get(
                "longitude"
            )
        )

        lat2 = float(
            d2.get(
                "latitude"
            )
        )

        lon2 = float(
            d2.get(
                "longitude"
            )
        )

    except:

        return 0.0

    straight_line = haversine(
        lat1,
        lon1,
        lat2,
        lon2
    )

    return (
        straight_line
        /
        profile[
            "train_speed"
        ]
    )


# ============================================================
# ROUTE STATS
# ============================================================

def route_distance(
    graph,
    path
):

    total = 0.0

    for u, v in zip(
        path[:-1],
        path[1:]
    ):

        try:

            total += float(
                graph[u][v][
                    "distance_km"
                ]
            )

        except:

            pass

    return total


def route_time(
    graph,
    path,
    profile
):

    total = 0.0

    for u, v in zip(
        path[:-1],
        path[1:]
    ):

        data = graph[u][v]

        cost = edge_cost(
            data,
            profile
        )

        if cost is not None:
            total += cost

    return total


# ============================================================
# ROUTE CORRIDOR SUMMARY
# ============================================================

def route_corridors(
    graph,
    path
):

    corridor_ids = []

    for u, v in zip(
        path[:-1],
        path[1:]
    ):

        value = graph[u][v].get(
            "corridor_ids"
        )

        if not value:
            continue

        for corridor_id in str(
            value
        ).split(","):

            corridor_id = corridor_id.strip()

            if (
                corridor_id
                and
                corridor_id not in corridor_ids
            ):

                corridor_ids.append(
                    corridor_id
                )

    return corridor_ids


def print_corridor_summary(
    graph,
    path
):

    ids = route_corridors(
        graph,
        path
    )

    print()
    print("-" * 75)
    print("CORRIDOR DATA ON SELECTED ROUTE")
    print("-" * 75)

    if not ids:

        print(
            "No mapped corridor metadata was found "
            "on this route."
        )

        return

    for corridor_id in ids:

        meta = corridor_meta.get(
            corridor_id
        )

        if not meta:
            continue

        print()
        print(
            f"Corridor: {corridor_id}"
        )

        print(
            f"  Corridor length     : "
            f"{meta.get('length_km', 'unknown')}"
        )

        print(
            f"  Tracks              : "
            f"{meta.get('number_of_tracks', 'unknown')}"
        )

        print(
            f"  Electrification     : "
            f"{meta.get('electrification', 'unknown')}"
        )

        print(
            f"  Max speed           : "
            f"{meta.get('max_speed_kmph', 'unknown')}"
        )

        print(
            f"  Train count         : "
            f"{meta.get('total_train_count', 'unknown')}"
        )

        print(
            f"  Operating days      : "
            f"{meta.get('operating_days', 'unknown')}"
        )

        print(
            f"  Zone                : "
            f"{meta.get('zone_code', 'unknown')}"
        )

        print(
            f"  Division            : "
            f"{meta.get('division', 'unknown')}"
        )


# ============================================================
# A* SEARCH
# ============================================================

def run_astar(
    graph,
    source,
    target,
    profile,
    title
):

    print()
    print("=" * 75)
    print(title)
    print("=" * 75)

    def weight(
        u,
        v,
        data
    ):

        return edge_cost(
            data,
            profile
        )

    try:

        path = nx.astar_path(
            graph,
            source,
            target,
            weight=weight,
            heuristic=lambda a, b:
                time_heuristic(
                    graph,
                    profile,
                    a,
                    b
                )
        )

    except nx.NetworkXNoPath:

        print(
            "\nNo feasible physical route exists "
            "under the active constraints."
        )

        return None

    except Exception as e:

        print(
            "\nA* error:"
        )

        print(e)

        return None

    distance = route_distance(
        graph,
        path
    )

    minutes = (
        route_time(
            graph,
            path,
            profile
        )
        *
        60
    )

    print()
    print(
        f"Stations              : {len(path)}"
    )

    print(
        f"Physical edges        : {len(path) - 1}"
    )

    print(
        f"Distance              : "
        f"{distance:.2f} km"
    )

    print(
        f"Estimated running time: "
        f"{minutes:.1f} minutes"
    )

    print()
    print("-" * 75)
    print("ROUTE")
    print("-" * 75)

    for i, node in enumerate(
        path,
        start=1
    ):

        print(
            f"{i:3d}. "
            f"{station_display(node)}"
        )

    print()
    print("-" * 75)
    print("EDGE DETAILS")
    print("-" * 75)

    for i, (
        u,
        v
    ) in enumerate(
        zip(
            path[:-1],
            path[1:]
        ),
        start=1
    ):

        data = graph[u][v]

        distance_value = data.get(
            "distance_km",
            "unknown"
        )

        tracks = data.get(
            "number_of_tracks",
            "unknown"
        )

        electrification = data.get(
            "electrification",
            "unknown"
        )

        speed = data.get(
            "max_speed_kmph",
            "unknown"
        )

        train_count = data.get(
            "total_train_count",
            "unknown"
        )

        corridors = data.get(
            "corridor_ids",
            "none"
        )

        print()
        print(
            f"{i:3d}. "
            f"{station_display(u)}"
            f" -> "
            f"{station_display(v)}"
        )

        print(
            f"     Distance        : "
            f"{distance_value}"
        )

        print(
            f"     Tracks          : "
            f"{tracks}"
        )

        print(
            f"     Electrification : "
            f"{electrification}"
        )

        print(
            f"     Max speed       : "
            f"{speed}"
        )

        print(
            f"     Train count     : "
            f"{train_count}"
        )

        print(
            f"     Corridor IDs    : "
            f"{corridors}"
        )

    print_corridor_summary(
        graph,
        path
    )

    return path


# ============================================================
# PHYSICAL SECTION BLOCK
# ============================================================

def find_block_section(
    block_from,
    block_to
):

    try:

        return nx.shortest_path(
            G,
            block_from,
            block_to,
            weight="distance_km"
        )

    except nx.NetworkXNoPath:

        try:

            return nx.shortest_path(
                G.to_undirected(),
                block_from,
                block_to,
                weight="distance_km"
            )

        except nx.NetworkXNoPath:

            return None


def block_section(
    graph,
    section_path
):

    blocked = []

    for u, v in zip(
        section_path[:-1],
        section_path[1:]
    ):

        if not graph.has_edge(
            u,
            v
        ):
            continue

        blocked.append(
            (
                u,
                v,
                graph[u][v].get(
                    "distance_km",
                    0
                )
            )
        )

        graph.remove_edge(
            u,
            v
        )

        # If the opposite direction exists, block it too.
        if graph.has_edge(
            v,
            u
        ):

            graph.remove_edge(
                v,
                u
            )

    return blocked


def print_blocked(
    blocked
):

    print()
    print("-" * 75)
    print("BLOCKED PHYSICAL SECTION")
    print("-" * 75)

    total = 0.0

    for i, (
        u,
        v,
        distance
    ) in enumerate(
        blocked,
        start=1
    ):

        try:
            value = float(
                distance
            )
        except:
            value = 0.0

        total += value

        print(
            f"{i:3d}. "
            f"{station_display(u)}"
            f" -> "
            f"{station_display(v)}"
            f" : {value:.2f} km"
        )

    print("-" * 75)

    print(
        f"Blocked distance : "
        f"{total:.2f} km"
    )

    print(
        f"Blocked edges    : "
        f"{len(blocked)}"
    )


# ============================================================
# MAIN LOOP
# ============================================================

while True:

    print()
    print("=" * 75)
    print("ENTER ROUTE")
    print("=" * 75)

    source_input = input(
        "\nSOURCE station/code: "
    ).strip()

    if source_input.lower() == "exit":
        break

    source = find_station(
        source_input
    )

    if source is None:

        print(
            "\nSource station not found."
        )

        continue

    print(
        "Source:",
        station_display(source)
    )

    target_input = input(
        "DESTINATION station/code: "
    ).strip()

    if target_input.lower() == "exit":
        break

    target = find_station(
        target_input
    )

    if target is None:

        print(
            "\nDestination station not found."
        )

        continue

    print(
        "Destination:",
        station_display(target)
    )

    if source == target:

        print(
            "\nSource and destination are the same."
        )

        continue

    profile = get_profile()

    print()
    print_profile = profile

    print("-" * 75)
    print("ACTIVE CONSTRAINTS")
    print("-" * 75)

    print(
        f"Service type               : "
        f"{profile['service_type']}"
    )

    print(
        f"Train maximum speed        : "
        f"{profile['train_speed']:.1f} km/h"
    )

    print(
        f"Minimum tracks required    : "
        f"{profile['minimum_tracks']}"
    )

    print(
        f"Requires electrification   : "
        f"{'YES' if profile['requires_electric'] else 'NO'}"
    )

    normal_path = run_astar(
        G,
        source,
        target,
        profile,
        "NORMAL DATA-CONSTRAINED ROUTE"
    )

    if normal_path is None:
        continue

    block_choice = input(
        "\nDo you want to block a physical section? (y/n): "
    ).strip().lower()

    if block_choice not in (
        "y",
        "yes"
    ):

        continue

    block_from_input = input(
        "\nBLOCK FROM station/code: "
    ).strip()

    if block_from_input.lower() == "exit":
        break

    block_from = find_station(
        block_from_input
    )

    if block_from is None:

        print(
            "\nBlock-start station not found."
        )

        continue

    block_to_input = input(
        "BLOCK TO station/code: "
    ).strip()

    if block_to_input.lower() == "exit":
        break

    block_to = find_station(
        block_to_input
    )

    if block_to is None:

        print(
            "\nBlock-end station not found."
        )

        continue

    section_path = find_block_section(
        block_from,
        block_to
    )

    if section_path is None:

        print(
            "\nNo physical section connects "
            "the selected block endpoints."
        )

        continue

    print()
    print(
        "Physical section selected:"
    )

    for node in section_path:

        print(
            f"  {station_display(node)}"
        )

    blocked_graph = G.copy()

    blocked = block_section(
        blocked_graph,
        section_path
    )

    if not blocked:

        print(
            "\nNo physical edges were blocked."
        )

        continue

    print_blocked(
        blocked
    )

    print()
    print(
        "Original graph remains unchanged."
    )

    alternate_path = run_astar(
        blocked_graph,
        source,
        target,
        profile,
        "ALTERNATE ROUTE AFTER BLOCK"
    )

    if alternate_path is not None:

        normal_distance = route_distance(
            G,
            normal_path
        )

        alternate_distance = route_distance(
            blocked_graph,
            alternate_path
        )

        print()
        print("=" * 75)
        print("ROUTE COMPARISON")
        print("=" * 75)

        print(
            f"\nNormal route distance    : "
            f"{normal_distance:.2f} km"
        )

        print(
            f"Alternate route distance : "
            f"{alternate_distance:.2f} km"
        )

        print(
            f"Extra distance            : "
            f"{alternate_distance - normal_distance:.2f} km"
        )

        if (
            normal_path
            !=
            alternate_path
        ):

            print(
                "\nRESULT: A different feasible "
                "physical route was found."
            )

        else:

            print(
                "\nRESULT: Route did not change."
            )

    else:

        print()
        print(
            "RESULT: No feasible alternate route."
        )


print()
print("RailFlow router terminated.")
