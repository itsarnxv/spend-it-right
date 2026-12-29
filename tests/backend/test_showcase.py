"""Offline contracts for the dedicated rehearsal importer."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from backend.app.models import Source
from backend.app.services.showcase import demo
from backend.scripts.seed_demo_showcase import CHANNELS, NS, parse
from backend.scripts.showcase_ml import history, outcome


def test_public_snapshot_requires_matching_channel_and_dated_video():
    channel = CHANNELS[0]
    body = f"""<feed xmlns="{NS["a"]}" xmlns:yt="{NS["yt"]}" xmlns:m="{NS["m"]}">
      <yt:channelId>{channel[2:]}</yt:channelId>
      <entry><yt:videoId>sampleClip1</yt:videoId><title>Audio tutorial</title>
      <published>2025-01-01T00:00:00Z</published>
      <m:group><m:community><m:statistics views="123"/></m:community></m:group></entry>
      <entry><title>Missing date</title></entry></feed>""".encode()
    assert not parse(body, CHANNELS[1])
    assert not parse(b"<!DOCTYPE feed>" + body, channel)
    [item] = parse(body, channel)
    assert item["views"] == 123 and item["kind"] == "PUBLIC_SNAPSHOT"
    assert parse(body.replace(b'views="123"', b""), channel)[0]["views"] is None


@pytest.mark.parametrize(
    "database,source,expected",
    [
        ("spend_it_right_demo", Source.DEMO_SEED, True),
        ("spend_it_right_demo", Source.OAUTH_VERIFIED, False),
        ("production", Source.DEMO_SEED, False),
    ],
)
def test_showcase_requires_database_and_source(database, source, expected):
    session = SimpleNamespace(
        sync_session=SimpleNamespace(post_source=source),
        bind=SimpleNamespace(url=SimpleNamespace(database=database)),
    )
    assert demo(session) is expected


def test_replay_outcomes_are_later_than_all_history():
    end = datetime(2025, 3, 1, tzinfo=UTC)
    for i in range(12):
        rows = list(history(i, str(i), end))
        assert len(rows) == (39 if i == 10 else 60)
        assert rows[-1].published_at < outcome(i, 0, str(i), end).published_at
        assert rows == list(history(i, str(i), end))
        assert all(row.data_source_type == "DEMO_SEED" for row in rows)
