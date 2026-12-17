
import ast
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import app.database.connection as connection_module


def test_get_db_closes_session(monkeypatch):
    """Vérifie que la session est fermée après utilisation."""

    mock_db = MagicMock()
    monkeypatch.setattr(
        connection_module,
        "SessionLocal",
        MagicMock(return_value=mock_db),
    )

    generator = connection_module.get_db()

    db = next(generator)

    assert db is mock_db

    with pytest.raises(StopIteration):
        next(generator)

    mock_db.close.assert_called_once()


def test_connection_success(monkeypatch, capsys):
    """Vérifie le comportement lorsque la connexion réussit."""

    mock_connection = MagicMock()
    mock_result = MagicMock()
    mock_result.fetchone.return_value = ("veille_telecom", "postgres")

    mock_connection.execute.return_value = mock_result

    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = (
        mock_connection
    )

    monkeypatch.setattr(
        connection_module,
        "engine",
        mock_engine,
    )

    connection_module.test_connection()

    mock_engine.connect.assert_called_once()
    mock_connection.execute.assert_called_once()
    mock_result.fetchone.assert_called_once()

    output = capsys.readouterr().out

    assert "Connexion SQLAlchemy réussie" in output
    assert "veille_telecom" in output
    assert "postgres" in output


def test_connection_error(monkeypatch, capsys):
    """Vérifie le comportement lorsque la connexion échoue."""

    mock_engine = MagicMock()
    mock_engine.connect.side_effect = Exception(
        "Erreur PostgreSQL simulée"
    )

    monkeypatch.setattr(
        connection_module,
        "engine",
        mock_engine,
    )

    connection_module.test_connection()

    mock_engine.connect.assert_called_once()

    output = capsys.readouterr().out

    assert "Erreur de connexion SQLAlchemy" in output
    assert "Erreur PostgreSQL simulée" in output


def test_main_entry_point():
    """Vérifie le point d'entrée du script."""

    source_path = Path(connection_module.__file__)
    source = source_path.read_text(encoding="utf-8")

    tree = ast.parse(source)

    entry_point = tree.body[-1]

    mock_test_connection = MagicMock()

    namespace = {
        "__name__": "__main__",
        "test_connection": mock_test_connection,
    }

    compiled = compile(
        ast.Module(
            body=[entry_point],
            type_ignores=[],
        ),
        str(source_path),
        "exec",
    )

    exec(compiled, namespace)

    mock_test_connection.assert_called_once()
