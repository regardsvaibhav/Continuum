"""Read-only national simulation. No model downloads, AWS calls or writes during queries."""
from .network import (
    AS_OF, DAYS, REGIONS, SEED, START, SUPPLIERS, TIERS, VERSION,
    COMPACT_PRODUCTS, catalogue, compact_facilities, directory, districts, facilities, facility, lanes, products,
)
from .scenarios import bulletins, corridor, scenarios
from .simulation import compact_position, history, position

__all__ = ["overview", "districts", "facilities", "facility", "products", "history",
           "position", "corridor", "scenarios", "bulletins", "lanes",
           "COMPACT_PRODUCTS", "compact_facilities", "compact_position"]


def overview():
    states, areas, _ = directory()
    n = sum(r["facilities"] for r in states.values())
    series = sum(total * size for total, size, _ in TIERS.values())
    # Per-site and backbone counts are independently checked in the publication validator.
    links = n * 5 + 2 * (len(areas) + len(states)) + SUPPLIERS + len(REGIONS) + 1
    return {
        "datasetId": VERSION, "synthetic": True, "asOf": AS_OF, "seed": SEED,
        "historyStart": START.isoformat(), "geographyVersion": "LGD 2026-12-08",
        "counts": {"jurisdictions": len(states), "districts": len(areas), "facilities": n,
                   "products": len(catalogue()), "activeSeries": series, "historyDays": DAYS,
                   "dailyObservations": series * DAYS, "lanes": links, "suppliers": SUPPLIERS,
                   "regionalDepots": len(REGIONS), "hubs": len(states), "stores": len(areas)},
        "states": [dict(s) for s in sorted(states.values(), key=lambda s: s["name"])],
        "scenarios": scenarios(), "historyMode": "generated_on_demand",
    }
