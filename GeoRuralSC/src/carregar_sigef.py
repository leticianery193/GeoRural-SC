import os
from urllib.parse import unquote

from qgis.core import QgsProject, QgsProviderRegistry, QgsVectorLayer


_CAMINHO_SIGEF_PADRAO = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        os.pardir,
        "dados",
        "originais",
        "SC_SIGEF_PARCELAS.gpkg",
    )
)
_NOME_CAMADA_SIGEF = "SIGEF_PARCELAS_SC"


def _normalizar_caminho(caminho):
    return os.path.normcase(
        os.path.realpath(os.path.abspath(os.path.normpath(caminho)))
    )


def _componentes_fonte(camada):
    fonte = camada.source()
    caminho = None
    nome_camada = None

    try:
        componentes = QgsProviderRegistry.instance().decodeUri(
            "ogr",
            fonte,
        )
    except (RuntimeError, TypeError, ValueError):
        componentes = {}

    if componentes:
        caminho = componentes.get("path")
        nome_camada = (
            componentes.get("layerName")
            or componentes.get("layername")
        )

    if not caminho or not nome_camada:
        partes = fonte.split("|")
        caminho = caminho or partes[0]
        opcoes = {}
        for parte in partes[1:]:
            chave, separador, valor = parte.partition("=")
            if separador:
                opcoes[unquote(chave).strip().casefold()] = unquote(
                    valor
                ).strip().strip("\"'")
        nome_camada = nome_camada or opcoes.get("layername")

    if not caminho or not nome_camada:
        return None, None
    return _normalizar_caminho(unquote(str(caminho))), str(nome_camada)


def _corresponde_fonte(camada, caminho):
    if not isinstance(camada, QgsVectorLayer):
        return False
    caminho_camada, nome_camada = _componentes_fonte(camada)
    return (
        caminho_camada == _normalizar_caminho(caminho)
        and nome_camada is not None
        and nome_camada.casefold() == _NOME_CAMADA_SIGEF.casefold()
    )


def _resultado(sucesso, mensagem, camada=None):
    return {
        "sucesso": sucesso,
        "camada": camada,
        "mensagem": mensagem,
    }


def carregar_camada_sigef(caminho=_CAMINHO_SIGEF_PADRAO):
    """Localiza ou carrega a camada SIGEF-PARCELAS_SC no projeto QGIS."""

    caminho = os.path.abspath(os.fspath(caminho))
    if not os.path.isfile(caminho):
        return _resultado(
            False,
            "O GeoPackage local do SIGEF não foi encontrado: {}".format(
                caminho
            ),
        )

    projeto = QgsProject.instance()
    correspondentes = [
        camada
        for camada in projeto.mapLayers().values()
        if _corresponde_fonte(camada, caminho)
    ]
    validas = []
    for camada in correspondentes:
        try:
            if camada.isValid():
                validas.append(camada)
        except RuntimeError:
            continue

    if len(validas) > 1:
        return _resultado(
            False,
            "Há mais de uma camada SIGEF válida para a fonte local; "
            "nenhuma foi escolhida para evitar ambiguidade.",
        )
    if validas:
        return _resultado(
            True,
            "A camada local SIGEF já está carregada no projeto.",
            validas[0],
        )
    if correspondentes:
        return _resultado(
            False,
            "Já existe camada correspondente à fonte SIGEF, mas ela não "
            "está válida. Nenhuma duplicata foi criada.",
        )

    fonte = "{}|layername={}".format(caminho, _NOME_CAMADA_SIGEF)
    try:
        camada = QgsVectorLayer(
            fonte,
            _NOME_CAMADA_SIGEF,
            "ogr",
        )
    except (RuntimeError, TypeError, ValueError) as erro:
        return _resultado(
            False,
            "Falha ao criar a camada SIGEF pelo provider OGR: {}.".format(
                erro
            ),
        )
    if not camada.isValid():
        return _resultado(
            False,
            "Não foi possível abrir a camada interna {} do GeoPackage."
            .format(_NOME_CAMADA_SIGEF),
        )

    try:
        projeto.addMapLayer(camada)
    except (RuntimeError, TypeError, ValueError) as erro:
        return _resultado(
            False,
            "A camada SIGEF foi aberta, mas não pôde ser adicionada ao "
            "projeto: {}.".format(erro),
        )
    if projeto.mapLayer(camada.id()) is None:
        return _resultado(
            False,
            "A camada SIGEF foi aberta, mas não pôde ser adicionada ao "
            "projeto.",
        )

    return _resultado(
        True,
        "A camada local SIGEF foi carregada com sucesso.",
        camada,
    )
