"""Chronological feature construction with separate history-only and draft inputs."""

import math
import re
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from heapq import heappop, heappush
from itertools import groupby
from statistics import fmean, median, pstdev

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline

from ml_engine.agents.trend_scout.topics import FrozenTopics
from ml_engine.data.splits import DataLeakageError, Record, Split, SplitGuard, SplitRow

CTA = re.compile(r"\b(?:follow|subscribe|share|comment|click|join|save|tag|shop|sign up)\b", re.I)
DAY = timedelta(days=1)


def tier(followers: int) -> str:
    for limit, name in (
        (10_000, "NANO"),
        (100_000, "MICRO"),
        (500_000, "MID"),
        (1_000_000, "MACRO"),
    ):
        if followers < limit:
            return name
    return "MEGA"


class RunningMedian:
    """One max heap and one min heap for strictly earlier TRAIN results."""

    def __init__(self):
        self.left = []
        self.right = []

    def add(self, value):
        heappush(self.left, -value)
        heappush(self.right, -heappop(self.left))
        if len(self.right) > len(self.left):
            heappush(self.left, -heappop(self.right))

    def value(self):
        if not self.left:
            return None
        if len(self.left) > len(self.right):
            return -self.left[0]
        return (self.right[0] - self.left[0]) / 2


@dataclass
class History:
    posts: list[Record] = field(default_factory=list)
    topics: Counter = field(default_factory=Counter)

    def recent(self, t, days):
        start = bisect_left(self.posts, t - days * DAY, key=lambda p: p.published_at)
        return self.posts[start:]

    def slope(self, anchor: datetime) -> float:
        """Least-squares change in log(1 + performance) per week."""
        window = self.recent(anchor, 28)
        if len(window) < 3 or window[0].published_at == window[-1].published_at:
            return 0.0
        weeks = [(p.published_at - anchor) / (7 * DAY) for p in window]
        centered = np.array(weeks) - fmean(weeks)
        return float(centered @ np.log1p([p.performance for p in window]) / (centered @ centered))

    def features(self, followers, cold_start):
        # Without a planned date, anchor activity at the latest known observation.
        posts = self.posts
        recent = posts[-10:]
        values = [p.performance for p in recent]
        usual = median(values) if values else cold_start
        last = posts[-1] if posts else None
        anchor = last.published_at if last else None
        rates = [p.performance / p.followers for p in recent if p.followers]
        return {
            "usual_result": usual,
            "followers": last.followers if last else followers,
            "prior_posts": len(posts),
            **{f"lag_{i}": values[-i] if len(values) >= i else math.nan for i in (1, 3, 5, 10)},
            **{f"mean_{i}": fmean(values[-i:]) if values else math.nan for i in (3, 5, 10)},
            "std_10": pstdev(values) if values else math.nan,
            "iqr_10": np.ptp(np.percentile(values, [25, 75])) if values else math.nan,
            "engagement_rate": fmean(rates) if rates else math.nan,
            "recent_frequency_30d": len(self.recent(anchor, 30)) if last else 0,
            "last_gap_days": (anchor - posts[-2].published_at) / DAY
            if len(posts) >= 2
            else math.nan,
            "growth_slope_4w": self.slope(anchor) if last else 0.0,
        }


def draft_features(history: History, post: Record, topic: int, embedding):
    t = post.published_at
    caption = post.caption
    phase = math.tau * (t.hour + t.minute / 60) / 24
    return {
        "days_since_last_post": (t - history.posts[-1].published_at) / DAY
        if history.posts
        else math.nan,
        "posts_per_30d": len(history.recent(t, 30)),
        "scheduled_growth_slope_4w": history.slope(t),
        "character_count": len(caption),
        "word_count": len(caption.split()),
        "hashtag_count": len(re.findall(r"(?<!\w)#\w+", caption)),
        "question": int("?" in caption),
        "cta": int(bool(CTA.search(caption))),
        "topic_id": str(topic),
        "topic_affinity": history.topics[topic] / max(len(history.posts), 1),
        "weekday": t.weekday(),
        "hour_sin": math.sin(phase),
        "hour_cos": math.cos(phase),
        "month": t.month,
        **{f"caption_{i}": x for i, x in enumerate(embedding)},
    }


@dataclass(frozen=True)
class Batch:
    rows: tuple[SplitRow, ...]
    history: pd.DataFrame
    draft: pd.DataFrame

    @property
    def results(self):
        return np.array([r.record.performance for r in self.rows], dtype=float)

    @property
    def targets(self):
        return np.log1p(self.results) - np.log1p(self.history.usual_result.to_numpy())

    def inputs(self, with_draft: bool):
        return pd.concat([self.history, self.draft], axis=1) if with_draft else self.history


def fit_caption_encoder(train: tuple[SplitRow, ...]):
    posts = SplitGuard.training_rows(train)
    vectorizer = TfidfVectorizer(
        sublinear_tf=True, max_features=20_000, token_pattern=r"(?u)\b\w+\b"
    )
    tf = vectorizer.fit_transform([p.caption for p in posts])
    svd = TruncatedSVD(n_components=min(8, tf.shape[1]), random_state=42).fit(tf)
    return make_pipeline(vectorizer, svd)


class FeatureBuilder:
    def __init__(self, topics: FrozenTopics, encoder):
        self.topics = topics
        self.encoder = encoder
        self.creators = defaultdict(History)
        self.tiers = defaultdict(RunningMedian)
        self.global_median = RunningMedian()
        self.last_time: datetime | None = None

    def build(self, rows: tuple[SplitRow, ...]) -> Batch:
        if not rows or (self.last_time and rows[0].published_at <= self.last_time):
            raise DataLeakageError("Use complete batches in strictly increasing timestamp order")
        if any(a.published_at > b.published_at for a, b in zip(rows, rows[1:], strict=False)):
            raise DataLeakageError("Posts must be ordered by publication time")
        ids = self.topics.transform(rows)
        embeddings = self.encoder.transform([r.record.caption for r in rows])
        history, draft = [], []
        indexed = zip(rows, ids, embeddings, strict=True)
        for t, group in groupby(indexed, key=lambda item: item[0].published_at):
            simultaneous = list(group)
            for row, topic, vector in simultaneous:
                post = row.record
                state = self.creators[post.creator_id]
                cold = self.tiers[tier(post.followers)].value()
                if cold is None:
                    cold = self.global_median.value() or 0
                history.append(state.features(post.followers, cold))
                draft.append(draft_features(state, post, topic, vector))
            # No target, including another creator's tier observation, is visible at t.
            for row, topic, _ in simultaneous:
                post = row.record
                state = self.creators[post.creator_id]
                state.posts.append(post)
                state.topics[topic] += 1
                if row.split == Split.TRAIN:
                    self.tiers[tier(post.followers)].add(post.performance)
                    self.global_median.add(post.performance)
            self.last_time = t
        return Batch(rows, pd.DataFrame(history), pd.DataFrame(draft))

    def next_posts(self) -> pd.DataFrame:
        return pd.DataFrame.from_dict(
            {
                key: state.features(state.posts[-1].followers, 0)
                for key, state in self.creators.items()
            },
            orient="index",
        )
