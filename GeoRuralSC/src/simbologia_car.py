from qgis.core import (
    QgsFillSymbol,
    QgsRuleBasedRenderer,
    QgsVectorLayer,
    QgsWkbTypes,
)


_REGRAS = (
    (
        "CAR pendente",
        "coalesce(\"ind_status\" = 'PE', FALSE)",
        "#E8A39A",
    ),
    (
        "Aguardando análise",
        "NOT coalesce(\"ind_status\" = 'PE', FALSE) "
        "AND coalesce(\"des_condic\" = 'Aguardando análise', FALSE)",
        "#E5C17B",
    ),
    (
        "Ativo — análise concluída",
        # Nenhum valor de des_condic foi validado para esta situação.
        "FALSE",
        "#83A89B",
    ),
    (
        "Outras condições",
        "NOT coalesce(\"ind_status\" = 'PE', FALSE) "
        "AND NOT coalesce("
        "\"des_condic\" = 'Aguardando análise', FALSE)",
        "#B5A4C8",
    ),
)


def aplicar_simbologia_car(camada):
    """Aplica regras de simbologia cadastral à camada poligonal do CAR."""

    if not isinstance(camada, QgsVectorLayer) or not camada.isValid():
        print("Erro: é necessária uma camada vetorial válida.")
        return False

    if camada.geometryType() != QgsWkbTypes.PolygonGeometry:
        print("Erro: a camada AREA_IMOVEL precisa conter polígonos.")
        return False

    campos = camada.fields()
    campos_ausentes = [
        nome
        for nome in ("ind_status", "des_condic")
        if campos.indexFromName(nome) == -1
    ]
    if campos_ausentes:
        print(
            "Erro: campo(s) necessário(s) ausente(s): {}".format(
                ", ".join(campos_ausentes)
            )
        )
        return False

    regra_raiz = QgsRuleBasedRenderer.Rule(None)
    for legenda, expressao, cor in _REGRAS:
        simbolo = QgsFillSymbol.createSimple(
            {
                "color": "{},{},{},140".format(
                    int(cor[1:3], 16),
                    int(cor[3:5], 16),
                    int(cor[5:7], 16),
                ),
                "style": "solid",
                "outline_color": "#59645D",
                "outline_style": "solid",
                "outline_width": "0.18",
                "outline_width_unit": "MM",
            }
        )
        regra = QgsRuleBasedRenderer.Rule(simbolo)
        regra.setLabel(legenda)
        regra.setFilterExpression(expressao)
        regra_raiz.appendChild(regra)

    camada.setRenderer(QgsRuleBasedRenderer(regra_raiz))
    camada.triggerRepaint()
    print("Simbologia cadastral do CAR aplicada com sucesso.")
    return True
