
import importlib.util
import os
import re
import socket
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection, HTTPException


_HOST_ATUALIZACAO = "consulta.car.gov.br"
_CAMINHO_ATUALIZACAO = (
    "/api/theme/latest-update?theme=AREA_IMOVEL"
)

_PADRAO_TIMESTAMP = re.compile(r"^[0-9]+$")
_TIMEOUT_PADRAO = 10
_TAMANHO_MAXIMO_RESPOSTA = 128


def _obter_leitor_manifesto():
    try:
        from .metadados_car import ler_manifesto
    except ImportError:
        try:
            from metadados_car import ler_manifesto
        except ImportError:
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "metadados_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_metadados_car",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/metadados_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            ler_manifesto = modulo.ler_manifesto
    return ler_manifesto


def _formatar_data_hora_utc(data_hora):
    if data_hora is None:
        return None
    return data_hora.isoformat(timespec="milliseconds").replace(
        "+00:00",
        "Z",
    )


def _resultado(
    estado,
    mensagem,
    data_portal=None,
    data_registrada=None,
    data_hora_portal=None,
):
    return {
        "estado": estado,
        "data_consultada": (
            data_portal.isoformat() if data_portal is not None else None
        ),
        "data_hora_consultada_utc": _formatar_data_hora_utc(
            data_hora_portal
        ),
        "data_registrada": data_registrada,
        "mensagem": mensagem,
    }


def _consultar_data_portal(timeout):
    """Consulta exclusivamente o servidor oficial do CAR via HTTPS."""

    conexao = HTTPSConnection(
        _HOST_ATUALIZACAO,
        timeout=timeout,
    )

    try:
        conexao.request(
            "GET",
            _CAMINHO_ATUALIZACAO,
            headers={"Accept": "application/json"},
        )

        resposta = conexao.getresponse()

        if resposta.status != 200:
            raise HTTPException(
                "O portal respondeu com HTTP {} {}.".format(
                    resposta.status,
                    resposta.reason,
                )
            )

        conteudo = resposta.read(
            _TAMANHO_MAXIMO_RESPOSTA + 1
        )

    finally:
        conexao.close()

    if len(conteudo) > _TAMANHO_MAXIMO_RESPOSTA:
        raise ValueError(
            "A resposta do portal excedeu o tamanho esperado."
        )

    try:
        texto = conteudo.decode("ascii").strip()
    except UnicodeDecodeError as erro:
        raise ValueError(
            "A resposta do portal não contém um timestamp ASCII."
        ) from erro

    if not texto or _PADRAO_TIMESTAMP.fullmatch(texto) is None:
        raise ValueError(
            "A resposta do portal não é um timestamp inteiro em "
            "milissegundos."
        )

    timestamp_ms = int(texto)

    if timestamp_ms <= 0:
        raise ValueError(
            "O timestamp retornado não é positivo."
        )

    segundos, milissegundos = divmod(timestamp_ms, 1000)

    try:
        data_hora = datetime.fromtimestamp(
            segundos,
            tz=timezone.utc,
        ) + timedelta(milliseconds=milissegundos)

    except (OverflowError, OSError, ValueError) as erro:
        raise ValueError(
            "O timestamp do portal está fora do intervalo suportado."
        ) from erro

    return data_hora


def verificar_atualizacao(timeout=_TIMEOUT_PADRAO):
    """Consulta a data do tema AREA_IMOVEL e compara com o manifesto local."""

    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or timeout <= 0
    ):
        return _resultado(
            "erro",
            "O timeout deve ser um número positivo.",
        )

    try:
        data_hora_portal = _consultar_data_portal(timeout)

    except HTTPException as erro:
        return _resultado(
            "erro",
            "Falha HTTP ao consultar o portal: {}.".format(erro),
        )

    except (TimeoutError, socket.timeout, OSError) as erro:
        return _resultado(
            "erro",
            "Falha de rede ou timeout ao consultar o portal: {}.".format(
                erro
            ),
        )

    except ValueError as erro:
        return _resultado(
            "erro",
            "Resposta inválida do portal: {}.".format(erro),
        )

    data_portal = data_hora_portal.date()

    try:
        ler_manifesto = _obter_leitor_manifesto()
        manifesto = ler_manifesto()
        data_registrada = manifesto["official_update_date"]

    except (ImportError, OSError, ValueError, KeyError, TypeError) as erro:
        return _resultado(
            "erro",
            "Não foi possível ler ou validar a data oficial do manifesto: "
            "{}.".format(erro),
            data_portal=data_portal,
            data_hora_portal=data_hora_portal,
        )

    if data_registrada is None:
        return _resultado(
            "data_local_desconhecida",
            "O portal informa {}; o manifesto local não registra uma data "
            "oficial para comparação.".format(data_portal.isoformat()),
            data_portal=data_portal,
            data_hora_portal=data_hora_portal,
        )

    try:
        data_local = datetime.strptime(
            data_registrada,
            "%Y-%m-%d",
        ).date()

    except (TypeError, ValueError) as erro:
        return _resultado(
            "erro",
            "A data oficial registrada no manifesto é inválida: {}.".format(
                erro
            ),
            data_portal=data_portal,
            data_registrada=data_registrada,
            data_hora_portal=data_hora_portal,
        )

    if data_portal > data_local:
        return _resultado(
            "mais_recente",
            "O portal informa {}, posterior à data registrada {}. Isso "
            "indica uma data de atualização mais recente no portal, não "
            "confirma a atualização do arquivo local.".format(
                data_portal.isoformat(),
                data_local.isoformat(),
            ),
            data_portal=data_portal,
            data_registrada=data_registrada,
            data_hora_portal=data_hora_portal,
        )

    if data_portal == data_local:
        return _resultado(
            "mesma_data",
            "As datas do portal e do manifesto coincidem em {}. Nenhuma "
            "data mais recente foi identificada; isso não confirma a "
            "integridade nem a atualização do arquivo local.".format(
                data_portal.isoformat()
            ),
            data_portal=data_portal,
            data_registrada=data_registrada,
            data_hora_portal=data_hora_portal,
        )

    return _resultado(
        "erro",
        "A data do portal ({}) é anterior à data registrada no manifesto "
        "({}); a comparação não é conclusiva.".format(
            data_portal.isoformat(),
            data_local.isoformat(),
        ),
        data_portal=data_portal,
        data_registrada=data_registrada,
        data_hora_portal=data_hora_portal,
    )
