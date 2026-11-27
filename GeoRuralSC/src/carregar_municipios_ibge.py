import json
import os
import unicodedata
from urllib.parse import unquote

from qgis.core import (
    QgsFeature,
    QgsFeatureRequest,
    QgsFillSymbol,
    QgsProject,
    QgsVectorLayer,
    QgsWkbTypes,
)


_DIRETORIO_PROJETO = os.path.abspath(
    os.path.join(os.path.dirname(__file__), os.pardir)
)


def _caminho_dado_padrao(nome_arquivo):
    candidatos = (
        os.path.join(_DIRETORIO_PROJETO, "dados", "originais", nome_arquivo),
        os.path.join(_DIRETORIO_PROJETO, "dados", nome_arquivo),
    )
    return next(
        (caminho for caminho in candidatos if os.path.isfile(caminho)),
        candidatos[0],
    )


_CAMINHO_SOLICITADO = _caminho_dado_padrao("SC_MUNICIPIOS_IBGE.gpkg")
_CAMADA_SOLICITADA = "MUNICIPIOS_SC"
_CAMINHO_FALLBACK = _caminho_dado_padrao("municipios_sc.gpkg")
_CAMADA_FALLBACK = "sc_municipios_2025"
_FONTE_CONFIGURADA = False
_PROPRIEDADE_AUXILIAR = "geocar/sigef/limite_municipal"
_PROPRIEDADE_CODIGO = "geocar/sigef/cd_mun"
_PROPRIEDADE_ORDEM_ANTERIOR = "geocar/sigef/ordem_camadas_anterior"
_PROPRIEDADE_ORDEM_PERSONALIZADA = (
    "geocar/sigef/ordem_personalizada_anterior"
)
_PROPRIEDADE_VISIBILIDADE_ANTERIOR = (
    "geocar/sigef/visibilidade_anterior"
)
_CAMPOS = ("CD_MUN", "NM_MUN", "CD_UF")


def _fonte_disponivel():
    if _FONTE_CONFIGURADA:
        if not os.path.isfile(_CAMINHO_SOLICITADO):
            raise OSError(
                "O arquivo GeoPackage de municípios configurado não foi "
                "encontrado: {}.".format(_CAMINHO_SOLICITADO or "(não definido)")
            )
        return _CAMINHO_SOLICITADO, _CAMADA_SOLICITADA, ""
    if os.path.isfile(_CAMINHO_SOLICITADO):
        return _CAMINHO_SOLICITADO, _CAMADA_SOLICITADA, ""
    if os.path.isfile(_CAMINHO_FALLBACK):
        return (
            _CAMINHO_FALLBACK,
            _CAMADA_FALLBACK,
            "A fonte SC_MUNICIPIOS_IBGE.gpkg não está presente; "
            "foi usada a malha IBGE 2025 local municipios_sc.gpkg.",
        )
    raise OSError(
        "Não foi encontrada a malha municipal IBGE. Esperado: {}.".format(
            _CAMINHO_SOLICITADO
        )
    )


def configurar_fonte_municipios(caminho, nome_camada):
    """Define a fonte municipal externa do plugin, sem carregá-la no projeto."""
    global _CAMINHO_SOLICITADO
    global _CAMADA_SOLICITADA
    global _FONTE_CONFIGURADA

    _FONTE_CONFIGURADA = True
    _CAMINHO_SOLICITADO = os.path.abspath(caminho) if caminho else ""
    _CAMADA_SOLICITADA = nome_camada or ""


def _normalizar_caminho(caminho):
    return os.path.normcase(
        os.path.realpath(os.path.abspath(os.path.normpath(caminho)))
    )


def _componentes_fonte(camada):
    partes = camada.source().split("|")
    caminho = unquote(partes[0]).strip().strip("\"'")
    opcoes = {}
    for parte in partes[1:]:
        chave, separador, valor = parte.partition("=")
        if separador:
            opcoes[unquote(chave).strip().casefold()] = unquote(
                valor
            ).strip().strip("\"'")
    nome_camada = opcoes.get("layername")
    if not caminho or not nome_camada:
        return None, None
    return _normalizar_caminho(caminho), nome_camada.casefold()


def _validar_camada(camada):
    if not isinstance(camada, QgsVectorLayer) or not camada.isValid():
        raise ValueError("A camada de municípios IBGE não é válida.")
    ausentes = [
        campo
        for campo in _CAMPOS
        if camada.fields().indexFromName(campo) == -1
    ]
    if ausentes:
        raise ValueError(
            "Campo(s) necessário(s) ausente(s) na malha IBGE: {}.".format(
                ", ".join(ausentes)
            )
        )
    if camada.crs().authid() != "EPSG:4674":
        raise ValueError(
            "A malha municipal deve estar em EPSG:4674; encontrada {}."
            .format(camada.crs().authid() or "SRC desconhecido")
        )


def carregar_camada_municipios_ibge():
    """Abre a malha IBGE local sem adicioná-la nem alterá-la no projeto."""

    caminho, nome_camada, observacao = _fonte_disponivel()
    fonte = "{}|layername={}".format(caminho, nome_camada)
    camada = QgsVectorLayer(
        fonte,
        "Municípios IBGE (consulta)",
        "ogr",
    )
    _validar_camada(camada)
    return {
        "camada": camada,
        "caminho": caminho,
        "layer_name": nome_camada,
        "mensagem": observacao,
    }


def listar_municipios_ibge(camada):
    """Retorna nomes e códigos IBGE SC, sem solicitar geometrias."""

    _validar_camada(camada)
    campos = camada.fields()
    requisicao = QgsFeatureRequest()
    requisicao.setFlags(QgsFeatureRequest.NoGeometry)
    requisicao.setSubsetOfAttributes(list(_CAMPOS), campos)

    municipios = {}
    for feicao in camada.getFeatures(requisicao):
        codigo = feicao.attribute("CD_MUN")
        nome = feicao.attribute("NM_MUN")
        codigo = str(codigo).strip() if codigo is not None else ""
        nome = str(nome).strip() if nome is not None else ""
        uf = feicao.attribute("CD_UF")
        uf = str(uf).strip() if uf is not None else ""

        if len(codigo) != 7 or not codigo.isascii() or not codigo.isdigit():
            raise ValueError(
                "A malha IBGE contém um CD_MUN inválido: {!r}.".format(
                    codigo
                )
            )
        if uf != "42":
            raise ValueError(
                "A malha contém registro fora de Santa Catarina "
                "(CD_UF={!r}).".format(uf)
            )
        if not nome:
            raise ValueError(
                "A malha IBGE contém município sem NM_MUN."
            )
        if codigo in municipios:
            raise ValueError(
                "CD_MUN duplicado na malha IBGE: {}.".format(codigo)
            )
        municipios[codigo] = nome

    if len(municipios) != 295:
        raise ValueError(
            "A malha IBGE deveria conter 295 municípios; foram "
            "encontrados {}.".format(len(municipios))
        )

    def chave_alfabetica(item):
        nome = item[1]
        sem_acentos = "".join(
            caractere
            for caractere in unicodedata.normalize("NFKD", nome)
            if not unicodedata.combining(caractere)
        )
        return sem_acentos.casefold(), nome.casefold()

    return sorted(municipios.items(), key=chave_alfabetica)


def obter_limite_municipal(camada, codigo_ibge):
    """Retorna a única feição municipal correspondente ao CD_MUN exato."""

    _validar_camada(camada)
    codigo = str(codigo_ibge)
    if len(codigo) != 7 or not codigo.isascii() or not codigo.isdigit():
        raise ValueError("CD_MUN deve conter exatamente sete dígitos.")

    requisicao = QgsFeatureRequest().setFilterExpression(
        '"CD_MUN" = \'{}\''.format(codigo)
    )
    feicoes = list(camada.getFeatures(requisicao))
    if len(feicoes) != 1:
        raise ValueError(
            "O CD_MUN {} corresponde a {} limites na malha IBGE; "
            "esperava-se exatamente um.".format(codigo, len(feicoes))
        )
    feicao = feicoes[0]
    geometria = feicao.geometry()
    if geometria is None or geometria.isNull() or geometria.isEmpty():
        raise ValueError(
            "O município {} não possui geometria utilizável.".format(
                codigo
            )
        )
    return feicao


def obter_camada_auxiliar(projeto=None):
    projeto = projeto or QgsProject.instance()
    camadas = [
        camada
        for camada in projeto.mapLayers().values()
        if camada.customProperty(_PROPRIEDADE_AUXILIAR, False)
    ]
    if len(camadas) > 1:
        raise RuntimeError(
            "Há mais de uma delimitação municipal auxiliar do GeoCAR; "
            "nenhuma foi escolhida."
        )
    return camadas[0] if camadas else None


def _criar_camada_auxiliar(camada_ibge, projeto):
    uri = "{}?crs={}".format(
        QgsWkbTypes.displayString(camada_ibge.wkbType()),
        camada_ibge.crs().authid(),
    )
    auxiliar = QgsVectorLayer(
        uri,
        "Limite municipal IBGE — SIGEF",
        "memory",
    )
    if not auxiliar.isValid():
        raise RuntimeError(
            "Não foi possível criar a camada auxiliar do limite municipal."
        )
    auxiliar.setCustomProperty(_PROPRIEDADE_AUXILIAR, True)
    auxiliar.setCustomProperty(_PROPRIEDADE_VISIBILIDADE_ANTERIOR, False)
    projeto.addMapLayer(auxiliar)
    no_auxiliar = projeto.layerTreeRoot().findLayer(auxiliar.id())
    if no_auxiliar is not None:
        no_auxiliar.setItemVisibilityChecked(False)
    return auxiliar


def _aplicar_simbologia_limite(auxiliar):
    simbolo = QgsFillSymbol.createSimple(
        {
            "style": "no",
            "outline_color": "#5D5147",
            "outline_style": "solid",
            "outline_width": "0.35",
            "outline_width_unit": "MM",
        }
    )
    auxiliar.renderer().setSymbol(simbolo)
    auxiliar.triggerRepaint()


def _posicionar_sobre_camada(projeto, camada, referencia=None):
    raiz = projeto.layerTreeRoot()
    if raiz.findLayer(camada.id()) is None:
        raise RuntimeError(
            "A delimitação municipal não está na árvore de camadas."
        )

    ordem_atual = (
        raiz.customLayerOrder()
        if raiz.hasCustomLayerOrder()
        else raiz.layerOrder()
    )
    ordem_salva = camada.customProperty(
        _PROPRIEDADE_ORDEM_ANTERIOR,
        None,
    )
    if ordem_salva is None:
        camada.setCustomProperty(
            _PROPRIEDADE_ORDEM_ANTERIOR,
            json.dumps([item.id() for item in ordem_atual]),
        )
        camada.setCustomProperty(
            _PROPRIEDADE_ORDEM_PERSONALIZADA,
            raiz.hasCustomLayerOrder(),
        )

    nova_ordem = [
        item for item in ordem_atual if item.id() != camada.id()
    ]
    indice = 0
    if referencia is not None:
        indice = next(
            (
                i
                for i, item in enumerate(nova_ordem)
                if item.id() == referencia.id()
            ),
            0,
        )
    nova_ordem.insert(indice, camada)
    raiz.setHasCustomLayerOrder(True)
    raiz.setCustomLayerOrder(nova_ordem)


def exibir_limite_municipal(
    camada_ibge,
    codigo_ibge,
    nome_municipio,
    projeto=None,
    camada_referencia=None,
):
    """Cria ou atualiza uma única camada auxiliar com o limite oficial."""

    projeto = projeto or QgsProject.instance()
    feicao = obter_limite_municipal(camada_ibge, codigo_ibge)
    auxiliar = obter_camada_auxiliar(projeto)
    criada = auxiliar is None
    if auxiliar is None:
        auxiliar = _criar_camada_auxiliar(camada_ibge, projeto)
    elif auxiliar.crs() != camada_ibge.crs():
        raise RuntimeError(
            "A delimitação municipal existente usa SRC incompatível."
        )
    _aplicar_simbologia_limite(auxiliar)

    try:
        _posicionar_sobre_camada(
            projeto,
            auxiliar,
            camada_referencia,
        )
        provedor = auxiliar.dataProvider()
        ids_anteriores = [
            feicao_existente.id()
            for feicao_existente in auxiliar.getFeatures()
        ]
        nova_feicao = QgsFeature(auxiliar.fields())
        nova_feicao.setGeometry(feicao.geometry())
        sucesso, adicionadas = provedor.addFeatures([nova_feicao])
        if not sucesso:
            raise RuntimeError(
                "Não foi possível atualizar a geometria do limite "
                "municipal."
            )
        if ids_anteriores and not provedor.deleteFeatures(ids_anteriores):
            ids_novos = [item.id() for item in adicionadas]
            if ids_novos:
                provedor.deleteFeatures(ids_novos)
            raise RuntimeError(
                "Não foi possível substituir o limite municipal anterior."
            )
        auxiliar.updateExtents()
        auxiliar.setName("Limite IBGE — {}".format(nome_municipio))
        auxiliar.setCustomProperty(
            _PROPRIEDADE_CODIGO,
            str(codigo_ibge),
        )
        no_auxiliar = projeto.layerTreeRoot().findLayer(auxiliar.id())
        if no_auxiliar is None:
            raise RuntimeError(
                "A delimitação municipal não está na árvore de camadas."
            )
        no_auxiliar.setItemVisibilityChecked(True)
        auxiliar.triggerRepaint()
    except (RuntimeError, TypeError, ValueError):
        if criada and projeto.mapLayer(auxiliar.id()) is not None:
            remover_limite_auxiliar(projeto)
        raise
    return auxiliar


def remover_limite_auxiliar(projeto=None):
    """Remove somente a camada auxiliar criada pelo GeoCAR."""

    projeto = projeto or QgsProject.instance()
    auxiliar = obter_camada_auxiliar(projeto)
    if auxiliar is not None:
        ordem_salva = auxiliar.customProperty(
            _PROPRIEDADE_ORDEM_ANTERIOR,
            None,
        )
        personalizada = auxiliar.customProperty(
            _PROPRIEDADE_ORDEM_PERSONALIZADA,
            False,
        )
        projeto.removeMapLayer(auxiliar.id())
        if ordem_salva is not None:
            try:
                ids_anteriores = json.loads(str(ordem_salva))
            except (TypeError, ValueError) as erro:
                raise RuntimeError(
                    "Não foi possível restaurar a ordem anterior das "
                    "camadas: {}.".format(erro)
                ) from erro
            camadas = projeto.mapLayers()
            ordem_restaurada = [
                camadas[identificador]
                for identificador in ids_anteriores
                if identificador in camadas
            ]
            ids_incluidos = {item.id() for item in ordem_restaurada}
            ordem_restaurada.extend(
                item
                for item in projeto.layerTreeRoot().layerOrder()
                if item.id() not in ids_incluidos
            )
            raiz = projeto.layerTreeRoot()
            raiz.setHasCustomLayerOrder(bool(personalizada))
            if personalizada:
                raiz.setCustomLayerOrder(ordem_restaurada)


def garantir_limite_acima_sigef(camada_sigef, projeto=None):
    """Torna o limite visível acima da camada SIGEF no render do mapa."""

    projeto = projeto or QgsProject.instance()
    auxiliar = obter_camada_auxiliar(projeto)
    if auxiliar is None:
        return None
    _aplicar_simbologia_limite(auxiliar)
    no_auxiliar = projeto.layerTreeRoot().findLayer(auxiliar.id())
    if no_auxiliar is None:
        raise RuntimeError(
            "A delimitação municipal não está na árvore de camadas."
        )
    no_auxiliar.setItemVisibilityChecked(True)
    _posicionar_sobre_camada(
        projeto,
        auxiliar,
        camada_sigef,
    )
    auxiliar.triggerRepaint()
    return auxiliar


def codigo_limite_auxiliar(camada):
    if camada is None or not camada.customProperty(
        _PROPRIEDADE_AUXILIAR,
        False,
    ):
        return None
    codigo = camada.customProperty(_PROPRIEDADE_CODIGO, "")
    return str(codigo) if codigo else None


def visibilidade_auxiliar_anterior(camada):
    if camada is None or not camada.customProperty(
        _PROPRIEDADE_AUXILIAR,
        False,
    ):
        return None
    valor = camada.customProperty(
        _PROPRIEDADE_VISIBILIDADE_ANTERIOR,
        False,
    )
    return bool(valor)
