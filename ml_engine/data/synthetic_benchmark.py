"""Generate explicitly synthetic test inputs. No database or network access."""

import argparse
import csv
import io
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ml_engine.data.ingest import COLUMNS, validate_csv

START = datetime(2024, 1, 1, 12, tzinfo=UTC)
END = datetime(2025, 3, 1, 12, tzinfo=UTC)
DEFAULT_PATH = Path("data/synthetic/demo_seed.csv")
ARCHETYPES = ("Mega low-engagement", "Micro consistent", "Mid rapid-growth", "Suspicious spike")

TOPICS = {
    "gaming": (
        "speedrunning",
        "cozy games",
        "retro arcades",
        "sim racing",
        "rhythm games",
        "indie RPGs",
        "mobile esports",
        "controller mods",
        "strategy games",
        "co-op adventures",
        "game streaming",
        "puzzle games",
        "flight simulators",
        "fantasy leagues",
        "game accessibility",
        "level design",
        "city builders",
        "handheld gaming",
        "fighting games",
        "VR fitness",
        "sandbox worlds",
        "survival games",
        "board games",
        "tactical shooters",
    ),
    "tech": (
        "mechanical keyboards",
        "budget phones",
        "3D printing",
        "cable management",
        "smart lighting",
        "mirrorless cameras",
        "laptop reviews",
        "coding workflows",
        "noise cancelling earbuds",
        "open source apps",
        "e-readers",
        "solar chargers",
        "compact PCs",
        "home networking",
        "digital drawing",
        "phone photography",
        "smart watches",
        "desk setups",
        "microphones",
        "robotics",
        "portable monitors",
        "video editing",
        "battery testing",
        "repairable gadgets",
    ),
    "lifestyle": (
        "meal prep",
        "urban cycling",
        "slow travel",
        "home workouts",
        "capsule wardrobes",
        "plant care",
        "coffee brewing",
        "trail running",
        "small apartments",
        "weekend hikes",
        "journaling",
        "skincare routines",
        "street food",
        "yoga flows",
        "sustainable fashion",
        "book clubs",
        "pottery",
        "sleep routines",
        "bread making",
        "thrift finds",
        "budget decor",
        "pet care",
        "mindful mornings",
        "balcony gardening",
    ),
}
OPENERS = (
    "My first week with {}",
    "Three things I learned about {}",
    "The beginner guide to {}",
    "What I wish I knew about {}",
    "Behind the scenes of {}",
    "A closer look at {}",
    "Trying {} on a budget",
    "A month of {} in 60 seconds",
    "Answering your questions on {}",
    "Testing your most requested tips for {}",
    "What changed my mind about {}",
)
NAMES = (
    "Nova Echo Moss Fern Circuit Lunar Iris Reef Cobalt Pine Orbit Lake Pixel Indigo Drift Cedar"
).split()
SUFFIXES = (
    "Works Studio Notes Lab Log Club Field Life Daily Lens Guide Room Play Corner "
    "Hours Space Journal Mode Show Hub"
).split()


def generate_csv(seed: int = 42) -> bytes:
    rng = random.Random(seed)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow((*COLUMNS, "data_source_type", "topic", "archetype"))
    for i in range(320):
        category = tuple(TOPICS)[i % 3]
        topics = TOPICS[category]
        primary = topics[(i // 3) % len(topics)]
        kind = (i // 16 + i) % 4
        count = 45 + i % 16
        creator = f"DEMO_SEED:{i + 1:04d}"
        name = f"Demo {NAMES[i % 16]} {SUFFIXES[i // 16]}"
        low, high, growth, rate, noise = (
            (1_100_000, 4_000_000, 0.001, 0.008, 0.18),
            (4_000, 20_000, 0.002, 0.22, 0.035),
            (55_000, 100_000, 0.023, 0.12, 0.16),
            (25_000, 90_000, 0.001, 0.055, 0.11),
        )[kind]
        followers = rng.randint(low, high)
        first = START if i == 0 else START + timedelta(hours=rng.randrange(24 * 10))
        last = END if i == 0 else END - timedelta(hours=rng.randrange(24 * 10))
        interval = (last - first).total_seconds() / (count - 1)
        spike_at = rng.randrange(20, count - 2)
        for j in range(count):
            jitter = rng.uniform(-0.36, 0.36) if 0 < j < count - 1 else 0
            published = first + timedelta(seconds=round(interval * (j + jitter)))
            if j:
                followers = round(followers * (1 + growth + rng.uniform(-0.001, 0.002)))
            topic = primary if j == 0 or rng.random() < 0.62 else rng.choice(topics)
            # Topic waves and weekends affect this post only. No future-based rescaling.
            wave = 1.6 if (published.month + topics.index(topic)) % 6 == 0 else 1.0
            weekend = 1.1 if published.weekday() >= 5 else 1
            boost = 45 if kind == 3 and j == spike_at else 1
            performance = round(
                followers * rate * wave * weekend * boost * rng.lognormvariate(0, noise)
            )
            caption = f"{rng.choice(OPENERS).format(topic)} #{category} #{topic.replace(' ', '')}"
            writer.writerow(
                (
                    creator,
                    name,
                    published.isoformat(),
                    caption,
                    performance,
                    followers,
                    "DEMO_SEED",
                    topic,
                    ARCHETYPES[kind],
                )
            )
    return output.getvalue().encode("utf-8")


def generate_benchmark(path: Path = DEFAULT_PATH, *, seed: int = 42) -> Path:
    data = generate_csv(seed)
    report = validate_csv(data, demo=True)
    if not report.valid:
        raise ValueError(report.errors)
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    try:
        with path.open("xb") as target:
            target.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise FileExistsError(
                "Choose a new output path to preserve the existing file."
            ) from None
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(f"DEMO_SEED CSV: {generate_benchmark(args.output, seed=args.seed)}")


if __name__ == "__main__":
    main()
