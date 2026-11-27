import json
import os
import re
import tempfile
from datetime import date, datetime, timezone


_CAMPOS_TEXTO = (
    "source_name",
    "source_url",
    "state",
    "dataset_theme",
    "layer_name",
    "local_filename",
)
_CAMPOS_DATA = (
    "official_update_date",
    "downloaded_at_utc",
    "sha256",
    "file_size_bytes",
    "metadata_recorded_at_utc",
)
_CAMPOS_PROCEDENCIA = frozenset(_CAMPOS_TEXTO + _CAMPOS_DATA[:-1])
_PADRAO_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
_CAMINHO_PADRAO = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        os.pardir,
        "dados",
        "metadados",
        "car_sc.json",
    )
)


def _manifesto_inicial():
    return {
        "schema_version": 1,
        "source_name": "SICAR — Consulta Pública",
        "source_url": "https://consulta.car.gov.br/geoservices",
        "state": "SC",
        "dataset_theme": "Perímetros dos Imóveis",
        "layer_name": "AREA_IMOVEL",
        "local_filename": "SC_AREA_IMOVEL.gpkg",
        "official_update_date": None,
        "downloaded_at_utc": None,
        "sha256": None,
        "file_size_bytes": None,
        "metadata_recorded_at_utc": None,
    }


def validar_manifesto(manifesto):
    if not isinstance(manifesto, dict):
        raise ValueError("O manifesto deve ser um objeto JSON.")

    campos_esperados = (
        "schema_version",
    ) + _CAMPOS_TEXTO + _CAMPOS_DATA
    ausentes = [campo for campo in campos_esperados if campo not in manifesto]
    if ausentes:
        raise ValueError(
            "Campo(s) obrigatório(s) ausente(s): {}".format(
                ", ".join(ausentes)
            )
        )

    versao = manifesto["schema_version"]
    if type(versao) is not int or versao != 1:
        raise ValueError("'schema_version' deve ser o inteiro 1.")

    for campo in _CAMPOS_TEXTO:
        valor = manifesto[campo]
        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(
                "'{}' deve ser um texto não vazio.".format(campo)
            )

    nome_arquivo = manifesto["local_filename"]
    if (
        os.path.basename(nome_arquivo) != nome_arquivo
        or "/" in nome_arquivo
        or "\\" in nome_arquivo
    ):
        raise ValueError(
            "'local_filename' deve conter somente o nome do arquivo."
        )

    data_oficial = manifesto["official_update_date"]
    if data_oficial is not None:
        if not isinstance(data_oficial, str):
            raise ValueError(
                "'official_update_date' deve ser uma data ISO ou null."
            )
        try:
            data_parseada = date.fromisoformat(data_oficial)
        except ValueError as erro:
            raise ValueError(
                "'official_update_date' deve usar o formato AAAA-MM-DD."
            ) from erro
        if data_parseada.isoformat() != data_oficial:
            raise ValueError(
                "'official_update_date' deve usar o formato AAAA-MM-DD."
            )

    for campo in ("downloaded_at_utc", "metadata_recorded_at_utc"):
        valor = manifesto[campo]
        if valor is None:
            continue
        if not isinstance(valor, str):
            raise ValueError(
                "'{}' deve ser uma data/hora ISO UTC ou null.".format(
                    campo
                )
            )
        try:
            data_hora = datetime.fromisoformat(
                valor[:-1] + "+00:00" if valor.endswith("Z") else valor
            )
        except ValueError as erro:
            raise ValueError(
                "'{}' deve ser uma data/hora ISO UTC.".format(campo)
            ) from erro
        if data_hora.tzinfo is None or data_hora.utcoffset() is None:
            raise ValueError(
                "'{}' deve indicar explicitamente UTC.".format(campo)
            )
        if data_hora.utcoffset().total_seconds() != 0:
            raise ValueError(
                "'{}' deve estar em UTC.".format(campo)
            )

    sha256 = manifesto["sha256"]
    if sha256 is not None and (
        not isinstance(sha256, str)
        or _PADRAO_SHA256.fullmatch(sha256) is None
    ):
        raise ValueError("'sha256' deve ter 64 dígitos hexadecimais ou null.")

    tamanho = manifesto["file_size_bytes"]
    if tamanho is not None and (
        type(tamanho) is not int or tamanho < 0
    ):
        raise ValueError(
            "'file_size_bytes' deve ser um inteiro não negativo ou null."
        )

    return manifesto


def ler_manifesto(caminho=_CAMINHO_PADRAO):
    with open(caminho, "r", encoding="utf-8") as arquivo:
        manifesto = json.load(arquivo)
    return validar_manifesto(manifesto)


def _serializar_manifesto_temporario(manifesto, pasta):
    descritor, temporario = tempfile.mkstemp(
        prefix=".car_sc.",
        suffix=".tmp",
        dir=pasta,
    )
    try:
        with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as arquivo:
            json.dump(
                manifesto,
                arquivo,
                ensure_ascii=False,
                indent=2,
            )
            arquivo.write("\n")
            arquivo.flush()
            os.fsync(arquivo.fileno())
    except Exception:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise
    return temporario


def salvar_manifesto(manifesto, caminho=_CAMINHO_PADRAO):
    validar_manifesto(manifesto)
    caminho = os.fspath(caminho)
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    temporario = _serializar_manifesto_temporario(manifesto, pasta)
    try:
        os.replace(temporario, caminho)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)


def criar_manifesto_inicial(caminho=_CAMINHO_PADRAO):
    caminho = os.fspath(caminho)
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)

    if os.path.exists(caminho):
        return ler_manifesto(caminho)

    temporario = _serializar_manifesto_temporario(
        _manifesto_inicial(),
        pasta,
    )
    try:
        try:
            os.link(temporario, caminho)
        except FileExistsError:
            return ler_manifesto(caminho)
    finally:
        if os.path.exists(temporario):
            os.unlink(temporario)

    return ler_manifesto(caminho)


def registrar_metadados_procedencia(caminho=_CAMINHO_PADRAO, **metadados):
    campos_invalidos = sorted(
        set(metadados) - _CAMPOS_PROCEDENCIA
    )
    if campos_invalidos:
        raise ValueError(
            "Campo(s) de procedência não permitido(s): {}".format(
                ", ".join(campos_invalidos)
            )
        )

    manifesto = criar_manifesto_inicial(caminho)
    manifesto.update(metadados)
    manifesto["metadata_recorded_at_utc"] = (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    validar_manifesto(manifesto)
    salvar_manifesto(manifesto, caminho)
    return manifesto
