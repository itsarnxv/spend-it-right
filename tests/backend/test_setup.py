from pathlib import Path

from dotenv import dotenv_values

from scripts.setup import init_env


def test_local_settings_are_consistent_and_preserved(tmp_path: Path, monkeypatch) -> None:
    template = (init_env.ROOT / ".env.example").read_bytes()
    (tmp_path / ".env.example").write_bytes(template)
    monkeypatch.setattr(init_env, "ROOT", tmp_path)
    init_env.main()
    output = tmp_path / ".env"
    values = dotenv_values(output)
    assert values["POSTGRES_PASSWORD"] in values["DATABASE_URL"]
    assert len(bytes.fromhex(values["AES_256_TOKEN_KEY"])) == 32
    assert values["JWT_ACCESS_SECRET"] != values["JWT_REFRESH_SECRET"]
    assert values["PRICING_MODE"] == "COMPETITION_RATE_CARD"
    assert all(value == "false" for key, value in values.items() if key.endswith("_OAUTH"))
    before = output.read_bytes()
    init_env.main()
    assert output.read_bytes() == before
