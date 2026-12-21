"""Einzelinstanz: der zweite Start meldet sich bei der ersten und beendet sich."""

from __future__ import annotations

import uuid

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from app.single_instance import ENV_ALLOW_MULTIPLE, SingleInstance, server_name


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def app_name():
    return f"Test-{uuid.uuid4().hex}"


def test_second_claim_fails_and_activates_the_first(qapp, app_name, monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_MULTIPLE, raising=False)
    first = SingleInstance(app_name)
    assert first.claim() is True
    window = QWidget()
    activated = []
    first.set_window(window)
    first.activate_window = lambda: activated.append(True)  # type: ignore[method-assign]
    second = SingleInstance(app_name)
    assert second.claim() is False
    for _ in range(20):
        qapp.processEvents()
        if activated:
            break
    assert activated


def test_claim_is_free_again_after_the_first_instance_ends(qapp, app_name, monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_MULTIPLE, raising=False)
    first = SingleInstance(app_name)
    assert first.claim() is True
    first._server.close()  # type: ignore[union-attr]
    first.deleteLater()
    assert SingleInstance(app_name).claim() is True


def test_env_variable_allows_several_instances(qapp, app_name, monkeypatch):
    monkeypatch.delenv(ENV_ALLOW_MULTIPLE, raising=False)
    first = SingleInstance(app_name)
    assert first.claim() is True
    monkeypatch.setenv(ENV_ALLOW_MULTIPLE, "1")
    assert SingleInstance(app_name).claim() is True


def test_name_depends_on_the_data_folder(monkeypatch):
    monkeypatch.setenv("MWG_DATASPACE", "C:/a")
    first = server_name("X")
    monkeypatch.setenv("MWG_DATASPACE", "C:/b")
    assert server_name("X") != first
