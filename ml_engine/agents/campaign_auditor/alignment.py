"""Apply a brief to precomputed creator embeddings without a model server."""

import math
import re
from collections import Counter

from .schemas import Brief, Candidate, Flag, Profile


def normalize(text: str):
    return " ".join(re.findall(r"\w+", text.lower()))


def unit(weights):
    length = math.sqrt(sum(v * v for v in weights.values()))
    return {k: v / length for k, v in weights.items()} if length else {}


def embedding(text, idf):
    counts = Counter(normalize(text).split())
    return unit({term: (1 + math.log(n)) * idf[term] for term, n in counts.items() if term in idf})


def content_vector(captions, idf):
    # Average normalized caption TF-IDF embeddings, then normalize for cosine scoring.
    total = Counter()
    for caption in captions:
        total.update(embedding(caption, idf))
    return unit(total)


class BriefScorer:
    def __init__(self, brief: Brief, idf: dict[str, float]):
        self.topics = embedding(" ".join(brief.target_topics), idf)
        audience = brief.target_audience
        self.audience = embedding(
            audience if isinstance(audience, str) else " ".join(audience), idf
        )
        self.avoid = {normalize(term): term for term in brief.things_to_avoid}

    def audit(self, key: str, profile: Profile) -> Candidate:
        def cosine(query):
            return min(1.0, max(0.0, sum(x * profile.vector.get(w, 0) for w, x in query.items())))

        topics = cosine(self.topics)
        audience = cosine(self.audience)
        fit = 0.75 * topics + 0.25 * audience
        flags = list(profile.integrity.integrity_flags)
        if fit < 0.10:
            flags.append(
                Flag(
                    code="BRIEF_MISMATCH",
                    score=1 - fit,
                    evidence=(
                        f"Limited caption overlap with target topics ({topics:.2f}) and "
                        f"audience language ({audience:.2f}). Review campaign fit."
                    ),
                )
            )
        conflicts = []
        for phrase, raw in self.avoid.items():
            matches = sum(f" {phrase} " in f" {text} " for text in profile.captions)
            if matches:
                conflicts.append(f"“{raw}” in {matches} of {len(profile.captions)} captions")
        if conflicts:
            flags.append(
                Flag(
                    code="AVOID_LIST_CONFLICT",
                    score=1,
                    evidence=(
                        "Avoid-list phrase matches include "
                        + ", ".join(conflicts)
                        + ". Review context."
                    ),
                )
            )
        return Candidate(
            creator_id=key,
            **profile.integrity.model_dump(exclude={"integrity_flags"}),
            integrity_flags=flags,
            brief_fit_score=0 if conflicts else fit,
            topic_similarity=topics,
            audience_similarity=audience,
            hard_violation_score=float(bool(conflicts)),
        )
