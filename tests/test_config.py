"""config.ini: Prüfung, Speichern, Standardwerte."""

from __future__ import annotations

from app import config


def test_defaults_valid() -> None:
    """Alle Standardwerte bestehen die eigene Prüfung."""
    for (section, key), param in config.PARAMS.items():
        assert config.validate(section, key, param.default) == param.default, (section, key)


def test_validate_rejects_and_normalizes() -> None:
    """Grenzen, Auswahl und Endungslisten."""
    assert config.validate("netz", "parallel", "0") is None
    assert config.validate("netz", "parallel", "8") == "8"
    assert config.validate("ablage", "vorhanden", "egal") is None
    assert config.validate("suche", "bild_endungen", ".JPG png, jpg") == "jpg, png"
    assert config.validate("suche", "bild_endungen", "jp/g") is None
    assert config.validate("netz", "robots", "nein") == "false"


def test_save_roundtrip() -> None:
    """Gespeicherte Werte kommen unverändert zurück (Wegwerf-Datenordner)."""
    values = config.raw_values()
    values[("suche", "tiefe")] = "2"
    values[("ablage", "unterordner")] = "keiner"
    config.save(values)
    assert config.raw_values() == values
    assert config.current().depth == 2
    config.save({key: p.default for key, p in config.PARAMS.items()})
    assert str(config.defaults().target_dir).endswith("Ablage")
