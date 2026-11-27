import os
from urllib.parse import unquote, urlsplit

from qgis.core import QgsProject, QgsProviderRegistry, QgsVectorLayer


def _normalizar_caminho(caminho):
    caminho = unquote(str(caminho)).strip().strip("\"'")
    if caminho.casefold().startswith("file://"):
        uri = urlsplit(caminho)
        caminho = unquote(uri.path)
        if uri.netloc:
            caminho = "//{}{}".format(uri.netloc, caminho)
        elif (
            len(caminho) >= 3
            and caminho[0] == "/"
            and caminho[2] == ":"
        ):
            caminho = caminho[1:]
    return os.path.normcase(
        os.path.realpath(os.path.abspath(os.path.normpath(caminho)))
    )


def _componentes_fonte(camada):
    fonte = camada.source()
    caminho = None
    tabela = None

    try:
        componentes = QgsProviderRegistry.instance().decodeUri(
            "ogr",
            fonte,
        )
    except (RuntimeError, TypeError, ValueError):
        componentes = {}

    if componentes:
        caminho = componentes.get("path")
        tabela = (
            componentes.get("layerName")
            or componentes.get("layername")
        )

    if not caminho or not tabela:
        partes = fonte.split("|")
        caminho = caminho or partes[0]
        opcoes = {}
        for parte in partes[1:]:
            chave, separador, valor = parte.partition("=")
            if separador:
                opcoes[unquote(chave).strip().casefold()] = unquote(
                    valor
                ).strip().strip("\"'")
        tabela = tabela or opcoes.get("layername")

    if not caminho or not tabela:
        return None, None
    return _normalizar_caminho(caminho), str(tabela).casefold()


def _corresponde_fonte(camada, caminho, tabela):
    if not isinstance(camada, QgsVectorLayer):
        return False
    caminho_camada, tabela_camada = _componentes_fonte(camada)
    return (
        caminho_camada == _normalizar_caminho(caminho)
        and tabela_camada == tabela.casefold()
    )


def carregar_camada_car(
    caminho,
    criar=True,
    camada_preferida=None,
):
    """Localiza ou carrega AREA_IMOVEL da fonte GeoPackage informada."""

    if not os.path.isfile(caminho):
        print("Erro: o arquivo GeoPackage não existe: {}".format(caminho))
        return None

    projeto = QgsProject.instance()
    correspondentes = [
        camada
        for camada in projeto.mapLayers().values()
        if _corresponde_fonte(camada, caminho, "AREA_IMOVEL")
    ]
    validas = []
    for camada in correspondentes:
        try:
            if camada.isValid():
                validas.append(camada)
        except RuntimeError:
            continue

    if any(camada is camada_preferida for camada in validas):
        print("A camada AREA_IMOVEL já está carregada no projeto.")
        return camada_preferida
    if len(validas) == 1:
        print("A camada AREA_IMOVEL já está carregada no projeto.")
        return validas[0]
    if len(validas) > 1:
        raise RuntimeError(
            "Há mais de uma camada AREA_IMOVEL válida para a fonte "
            "estadual; nenhuma foi escolhida para evitar ambiguidade."
        )
    if correspondentes:
        raise RuntimeError(
            "Já existe camada correspondente à fonte estadual, mas ela "
            "não está válida. Nenhuma duplicata foi criada."
        )
    if not criar:
        return None

    fonte = "{}|layername=AREA_IMOVEL".format(caminho)
    camada = QgsVectorLayer(fonte, "AREA_IMOVEL", "ogr")
    if not camada.isValid():
        print("Erro: não foi possível abrir a camada AREA_IMOVEL.")
        return None

    projeto.addMapLayer(camada)
    print("Camada AREA_IMOVEL carregada com sucesso.")
    return camada
