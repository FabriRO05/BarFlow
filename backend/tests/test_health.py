import os
import socket
from io import StringIO
from traceback import format_exception
from unittest.mock import MagicMock, Mock

import pymysql
import pytest
from dotenv import dotenv_values
from flask import Flask
from sqlalchemy.engine import Engine
from sqlalchemy.exc import TimeoutError

from backend.app import config, create_app, database
from backend.app.__main__ import main
from backend.app.models import Base


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    denied = Mock(side_effect=AssertionError("No se permite acceso a la red en las pruebas."))
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    yield
    denied.assert_not_called()


@pytest.fixture
def simulated_mysql(monkeypatch):
    monkeypatch.setattr(config, "dotenv_values", Mock(return_value={}))
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", "3307")
    monkeypatch.setenv("DB_NAME", "barflow_test")
    monkeypatch.setenv("DB_USER", "fixture_user")
    monkeypatch.setenv("DB_PASSWORD", "fixture-only")
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("FLASK_PORT", raising=False)
    connect = Mock(
        side_effect=AssertionError("El acceso real a MySQL está deshabilitado en las pruebas.")
    )
    monkeypatch.setattr(pymysql, "connect", connect)
    return connect


def test_health_returns_200_when_mysql_responds(monkeypatch, simulated_mysql):
    connection_context = MagicMock()
    monkeypatch.setattr(Engine, "connect", Mock(return_value=connection_context))
    app = create_app()

    response = app.test_client().get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "connected"}
    execute = connection_context.__enter__.return_value.execute
    execute.assert_called_once()
    assert str(execute.call_args.args[0]) == "SELECT 1"
    connection_context.__exit__.assert_called_once_with(None, None, None)
    simulated_mysql.assert_not_called()


def test_health_returns_503_when_mysql_connection_fails(simulated_mysql):
    simulated_mysql.side_effect = pymysql.err.OperationalError(2003, "Conexión simulada")
    app = create_app()
    simulated_mysql.assert_not_called()

    response = app.test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "degraded", "database": "unavailable"}
    simulated_mysql.assert_called_once()
    assert simulated_mysql.call_args.kwargs["port"] == 3307


def test_health_returns_503_when_the_pool_times_out(monkeypatch, simulated_mysql):
    monkeypatch.setattr(Engine, "connect", Mock(side_effect=TimeoutError("Pool ocupado")))

    response = create_app().test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "degraded", "database": "unavailable"}
    simulated_mysql.assert_not_called()


@pytest.mark.parametrize("missing_field", ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"])
def test_health_returns_503_without_database_configuration(
    monkeypatch, simulated_mysql, missing_field
):
    monkeypatch.delenv(missing_field)

    response = create_app().test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "degraded", "database": "unavailable"}
    simulated_mysql.assert_not_called()


def test_health_returns_500_without_exposing_error_details(monkeypatch, simulated_mysql, caplog):
    marker = "SECRETO_SINTETICO_HEALTH"
    monkeypatch.setenv("DB_PASSWORD", marker)
    connection_context = MagicMock()
    connection_context.__enter__.return_value.execute.side_effect = RuntimeError(
        f"detalle interno simulado {marker}"
    )
    monkeypatch.setattr(Engine, "connect", Mock(return_value=connection_context))

    response = create_app().test_client().get("/health")

    assert response.status_code == 500
    assert response.get_json() == {"status": "error", "database": "unknown"}
    assert "RuntimeError" in caplog.text
    assert "detalle interno simulado" not in caplog.text
    assert marker not in caplog.text
    assert marker not in response.get_data(as_text=True)
    connection_context.__exit__.assert_called_once()
    simulated_mysql.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("DB_HOST", " "),
        ("DB_HOST", "127.0.0.1:3307"),
        ("DB_HOST", "mysql://example.invalid"),
        ("DB_HOST", "fe80::1%bad scope"),
        ("DB_PORT", "abc"),
        ("DB_PORT", "0"),
        ("DB_PORT", "65536"),
        ("DB_PORT", "3306"),
        ("DB_NAME", " "),
        ("DB_USER", " "),
        ("DB_USER", " RoOt "),
        ("DB_PASSWORD", ""),
    ],
)
def test_factory_rejects_invalid_database_configuration(
    monkeypatch, simulated_mysql, caplog, field, value
):
    monkeypatch.setenv(field, value)
    engine = Mock()
    monkeypatch.setattr(database, "create_engine", engine)

    response = create_app().test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "degraded", "database": "unavailable"}
    assert field in caplog.text
    engine.assert_not_called()
    simulated_mysql.assert_not_called()


def test_legacy_database_url_does_not_supply_configuration(monkeypatch, simulated_mysql):
    monkeypatch.delenv("DB_HOST")
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://fixture@127.0.0.1:3307/fixture")

    assert create_app().test_client().get("/health").status_code == 503
    simulated_mysql.assert_not_called()


def test_driver_receives_special_characters_without_url_reparsing(monkeypatch, simulated_mysql):
    password = "fixture-@:/?#%+&=${LITERAL}"
    user = "fixture@user:+"
    db_name = "fixture/name"
    monkeypatch.setenv("DB_PASSWORD", password)
    monkeypatch.setenv("DB_USER", user)
    monkeypatch.setenv("DB_NAME", db_name)
    settings = config.load_settings()
    assert settings.database_url.drivername == "mysql+pymysql"
    assert password not in str(settings.database_url)
    assert password not in repr(settings)
    simulated_mysql.side_effect = pymysql.err.OperationalError(2003, "Conexión simulada")

    response = create_app().test_client().get("/health")

    assert response.status_code == 503
    simulated_mysql.assert_called_once()
    options = simulated_mysql.call_args.kwargs
    assert options["password"] == password
    assert options["user"] == user
    assert options["database"] == db_name
    assert options["host"] == "127.0.0.1"
    assert options["port"] == 3307


def test_configuration_error_creating_engine_is_redacted(monkeypatch, simulated_mysql, caplog):
    marker = "SECRETO_SINTETICO_CONFIG"
    monkeypatch.setenv("DB_PASSWORD", marker)
    engine = Mock(side_effect=ValueError(f"opción de conexión inválida: {marker}"))
    monkeypatch.setattr(database, "create_engine", engine)

    response = create_app().test_client().get("/health")

    assert response.status_code == 503
    assert "ValueError" in caplog.text
    assert marker not in caplog.text
    assert marker not in response.get_data(as_text=True)
    engine.assert_called_once()
    simulated_mysql.assert_not_called()


def test_unexpected_engine_error_still_identifies_failure(monkeypatch, simulated_mysql):
    marker = "SECRETO_SINTETICO_PROGRAMACION"
    monkeypatch.setenv("DB_PASSWORD", marker)

    def broken_engine(url, **options):
        raise TypeError(f"argumento interno inválido: {url.password}")

    monkeypatch.setattr(database, "create_engine", broken_engine)

    with pytest.raises(RuntimeError, match="TypeError en broken_engine") as error:
        create_app()

    assert marker not in "".join(format_exception(error.value))
    simulated_mysql.assert_not_called()


def test_dotenv_uses_process_precedence_and_preserves_literal_password(monkeypatch, simulated_mysql):
    monkeypatch.delenv("DB_PASSWORD")
    content = "DB_PORT=3306\nDB_PASSWORD='literal-${DB_USER}'\nFLASK_DEBUG=1\nFLASK_PORT=5050\n"
    read_dotenv = Mock(
        side_effect=lambda path, **options: dotenv_values(stream=StringIO(content), **options)
    )
    monkeypatch.setattr(config, "dotenv_values", read_dotenv)

    settings = config.load_settings()

    assert settings.database_url.port == 3307
    assert settings.database_url.password == "literal-${DB_USER}"
    assert settings.debug is True
    assert settings.port == 5050
    assert "DB_PASSWORD" not in os.environ
    read_dotenv.assert_called_once_with(config._ENV_FILE, interpolate=False)
    simulated_mysql.assert_not_called()


def test_module_launcher_uses_flask_port_and_debug(monkeypatch, simulated_mysql):
    monkeypatch.setenv("FLASK_PORT", "5050")
    monkeypatch.setenv("FLASK_DEBUG", "1")
    run = Mock()
    monkeypatch.setattr(Flask, "run", run)

    main()

    run.assert_called_once_with(port=5050, debug=True, load_dotenv=False)
    simulated_mysql.assert_not_called()


def test_invalid_flask_settings_use_defaults(monkeypatch, simulated_mysql, caplog):
    monkeypatch.setenv("FLASK_DEBUG", "invalid-fixture")
    monkeypatch.setenv("FLASK_PORT", "65536")

    app = create_app()

    assert app.debug is False
    assert app.config["FLASK_PORT"] == 5000
    assert "FLASK_DEBUG" in caplog.text
    assert "FLASK_PORT" in caplog.text
    assert "invalid-fixture" not in caplog.text
    simulated_mysql.assert_not_called()


def test_model_metadata_has_no_tables():
    assert not Base.metadata.tables
