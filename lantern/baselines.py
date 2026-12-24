"""Frozen arm names. Every trained arm receives the same teacher stream."""
ARMS = {
    "B0": "random legal", "B0m": "training majority", "B1": "reactive linear",
    "B2": "last non-tied sign by key (teacher)", "B3": "Elman-24",
    "B4": "ternary FSC-8", "B4p": "prediction-initialized FSC-8",
    "B5": "leaky summary and two recent events", "B6": "bounded belief counters",
    "C0": "FIFO", "C1": "LANTERN",
    "clear": "clear before tick", "frozen": "freeze writes", "random": "random eviction",
    "lru": "least recently updated", "noclash": "keep contradictory evidence",
    "nopred": "no prediction or predictive priority", "shuffle": "shuffled cue associations",
}
SEEDS = (113, 227, 331, 449, 557)
STRONG = ('B1','B2','B3','B4','B4p','B5','B6','C0')
SLOT_FLAGS = dict(C0=1, C1=0, clear=2, frozen=3, random=4, lru=5, noclash=6, nopred=7, shuffle=0)
