"""Fit caption topics once on TRAIN. Inference needs only a frozen mapper."""

import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.metrics import pairwise_distances_argmin
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import Normalizer

from ml_engine.data.splits import WINDOW, DataLeakageError, Source, SplitGuard, SplitRow

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


@lru_cache(maxsize=1)
def _encoder(revision: str):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "Install ml_engine/requirements-transformers.txt or use --tfidf"
        ) from exc
    return SentenceTransformer(MODEL, revision=revision, device="cpu", trust_remote_code=False)


def _embed(captions, revision):
    # Cache duplicate work only inside the current batch.
    unique, reverse = np.unique(np.asarray(captions, dtype=object), return_inverse=True)
    vectors = _encoder(revision).encode(
        unique.tolist(), normalize_embeddings=True, show_progress_bar=False
    )
    return vectors[reverse]


def _labels(captions, assignments, size):
    # c-TF-IDF with a document per class and corpus-wide term frequencies.
    if len(set(assignments)) != size:
        raise ValueError("Insufficient distinct TRAIN captions for the requested topics")
    # Count phrases within captions first, so bigrams never straddle separate posts.
    membership = csr_matrix(
        (np.ones(len(captions)), (assignments, np.arange(len(captions)))),
        shape=(size, len(captions)),
    )
    # Prefer readable phrases to repeated, concatenated hashtags in display labels.
    texts = [re.sub(r"#\w+", "", c).strip() or c for c in captions]
    vectorizer = CountVectorizer(stop_words="english", ngram_range=(1, 2), max_features=50_000)
    counts = membership @ vectorizer.fit_transform(texts)
    lengths = np.asarray(counts.sum(axis=1)).ravel()
    idf = np.log1p(lengths.mean() / np.asarray(counts.sum(axis=0)).ravel())
    scores = counts.multiply((1 / lengths.clip(min=1))[:, None]).multiply(idf).tocsr()
    terms = vectorizer.get_feature_names_out()
    labels = []
    for row in scores:
        keywords = []
        for j in np.argsort(-row.data, kind="stable"):
            if row.data[j] < 0.4 * row.data.max():
                break
            i = row.indices[j]
            word = terms[i]
            if not any(set(word.split()) & set(other.split()) for other in keywords):
                keywords.append(word)
            if len(keywords) == 3:
                break
        if not keywords:
            raise ValueError("Topic has no usable TRAIN keywords")
        labels.append(" / ".join(keywords))
    return tuple(labels)


@dataclass(frozen=True)
class FrozenTopics:
    source: Source
    train_until: datetime
    train_count: int
    revision: str | None
    projection: object | None
    centroids: np.ndarray
    labels: tuple[str, ...]

    @property
    def embedding(self):
        return f"{MODEL}@{self.revision}" if self.revision else "tfidf-svd"

    def transform(self, rows: tuple[SplitRow, ...]) -> np.ndarray:
        if not rows:
            return np.array([], dtype=int)
        return pairwise_distances_argmin(self.embed(rows), self.centroids)

    def embed(self, rows: tuple[SplitRow, ...]) -> np.ndarray:
        """Expose the same frozen, source-checked vectors for history comparisons."""
        if any(
            row.record.data_source_type != self.source
            or row.t_end - 2 * WINDOW != self.train_until
            or row.published_at > row.t_end
            for row in rows
        ):
            raise DataLeakageError("Topic assignment requires the original source and cutoff")
        if not rows:
            return np.empty((0, self.centroids.shape[1]))
        captions = [row.record.caption for row in rows]
        return (
            self.projection.transform(captions)
            if self.projection is not None
            else _embed(captions, self.revision)
        )


def freeze_topics(
    rows: tuple[SplitRow, ...],
    path: Path = Path("models/trend_scout_topics.joblib"),
    *,
    tfidf: bool = False,
    count: int = 60,
) -> FrozenTopics:
    records = SplitGuard.training_rows(rows)
    captions = [r.caption for r in records]
    if not 50 <= count <= len(set(captions)):
        raise ValueError("Need at least 50 topics and one distinct TRAIN caption per topic")
    projection = None
    if tfidf:
        tf = TfidfVectorizer(stop_words="english", sublinear_tf=True, max_features=50_000)
        sparse = tf.fit_transform(captions)
        reduction = make_pipeline(
            TruncatedSVD(n_components=min(64, sparse.shape[1]), random_state=42), Normalizer()
        )
        vectors = reduction.fit_transform(sparse)
        projection = make_pipeline(tf, reduction)
    else:
        vectors = _embed(captions, REVISION)
    kmeans = KMeans(n_clusters=count, n_init=5, random_state=42).fit(vectors)
    topics = FrozenTopics(
        records[0].data_source_type,
        rows[0].t_end - 2 * WINDOW,
        len(records),
        None if tfidf else REVISION,
        projection,
        kmeans.cluster_centers_,
        _labels(captions, kmeans.labels_, count),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / path.name
        joblib.dump(topics, temp, compress=3)
        # Reload only the file just written by this process, never user-provided pickle.
        frozen = joblib.load(temp)
        temp.replace(path)
    return frozen
