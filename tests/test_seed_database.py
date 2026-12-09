import pytest

from parking_reservation import seed
from parking_reservation.errors import KeyMissingError
from parking_reservation.storage.postgres.lots import PostgresLotRepository

pytestmark = pytest.mark.usefixtures("empty_database")


def _snapshot(lots):
    return {
        lot.number: (
            lot.id,
            tuple((spot.id, spot.number) for spot in lot.spots),
        )
        for lot in lots.lots().values()
    }


def test_seed_command_is_safe_to_run_twice(database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", database_url)

    seed.main()
    first_run = _snapshot(PostgresLotRepository(database_url).all())
    seed.main()
    second_run = _snapshot(PostgresLotRepository(database_url).all())

    assert first_run
    assert second_run == first_run


def test_broken_seed_file_adds_nothing(database_url, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", database_url)
    broken_seed = tmp_path / "broken_lots.json"
    broken_seed.write_text("[{}]", encoding="utf-8")
    load = seed.load
    monkeypatch.setattr(seed, "load", lambda _: load(broken_seed))

    with pytest.raises(KeyMissingError):
        seed.main()

    assert PostgresLotRepository(database_url).all().lots() == {}
