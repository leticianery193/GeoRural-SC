from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsFillSymbol,
    QgsRendererCategory,
    QgsVectorLayer,
    QgsVariantUtils,
    QgsWkbTypes,
)


_CORES_STATUS = (
    ("CERTIFICADA", "#8DD3C7"),
    ("REGISTRADA", "#BEBADA"),
    ("TITULACAO", "#FFFFB3"),
    ("APROVACAO_FISCAL", "#FB8072"),
)
_COR_NEUTRA = "#9E9E9E"
_COR_CONTORNO = "#59645D"
_OPACIDADE_PREENCHIMENTO = 140


def _cor_preenchimento(cor):
    vermelho = int(cor[1:3], 16)
    verde = int(cor[3:5], 16)
    azul = int(cor[5:7], 16)
    return "{},{},{},{}".format(
        vermelho,
        verde,
        azul,
        _OPACIDADE_PREENCHIMENTO,
    )


def _criar_simbolo(cor):
    return QgsFillSymbol.createSimple(
        {
            "color": _cor_preenchimento(cor),
            "style": "solid",
            "outline_color": _COR_CONTORNO,
            "outline_style": "solid",
            "outline_width": "0.12",
            "outline_width_unit": "MM",
        }
    )


def aplicar_simbologia_sigef(camada):
    """Aplica categorias pelo status real, sem alterar a fonte de dados."""

    if not isinstance(camada, QgsVectorLayer) or not camada.isValid():
        raise ValueError("É necessária uma camada vetorial SIGEF válida.")
    if camada.geometryType() != QgsWkbTypes.PolygonGeometry:
        raise ValueError("A camada SIGEF precisa conter polígonos.")

    indice_status = camada.fields().indexFromName("status")
    if indice_status == -1:
        raise ValueError("A camada SIGEF não contém o campo 'status'.")

    cores = dict(_CORES_STATUS)
    categorias = [
        QgsRendererCategory(valor, _criar_simbolo(cor), valor)
        for valor, cor in _CORES_STATUS
    ]
    valores_desconhecidos = {}
    possui_nulo = False

    for valor in camada.uniqueValues(indice_status):
        if QgsVariantUtils.isNull(valor):
            possui_nulo = True
            continue
        texto = str(valor)
        if texto not in cores:
            valores_desconhecidos[texto] = valor

    for texto, valor in sorted(valores_desconhecidos.items()):
        categorias.append(
            QgsRendererCategory(
                valor,
                _criar_simbolo(_COR_NEUTRA),
                texto,
            )
        )

    if possui_nulo:
        categorias.append(
            QgsRendererCategory(
                None,
                _criar_simbolo(_COR_NEUTRA),
                "(sem status)",
            )
        )

    renderer = QgsCategorizedSymbolRenderer("status", categorias)
    renderer.setSourceSymbol(_criar_simbolo(_COR_NEUTRA))
    camada.setRenderer(renderer)
    camada.triggerRepaint()
    return True
