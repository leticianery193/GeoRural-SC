"""Geração de relatório cartográfico PDF para a análise de confrontantes."""

import colorsys
import html
import math
import os
import re
import textwrap
from datetime import datetime

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont
from qgis.core import (
    Qgis,
    QgsCoordinateTransform,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsFillSymbol,
    QgsGeometry,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemScaleBar,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPalLayerSettings,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)


_CORES_SET3 = (
    "#8DD3C7",
    "#FFFFB3",
    "#BEBADA",
    "#FB8072",
    "#80B1D3",
    "#FDB462",
    "#B3DE69",
    "#FCCDE5",
    "#D9D9D9",
    "#BC80BD",
    "#CCEBC5",
    "#FFED6F",
)
_PADRAO_SET3 = (
    "solid",
    "dense4",
    "b_diagonal",
    "cross",
    "horizontal",
    "vertical",
)
_FONTE_TITULO = QFont("Arial", 16, QFont.Bold)
_FONTE_SUBTITULO = QFont("Arial", 9)
_FONTE_TEXTO = QFont("Arial", 8)
_FONTE_TABELA = QFont("Arial", 7)
_COR_TEXTO = QColor("#263238")
_COR_SECUNDARIA = QColor("#54636B")
_COR_DESTAQUE_ORIGEM = QColor("#454545")


def _texto(valor, ausente="Não informado"):
    if valor is None:
        return ausente
    try:
        if valor.isNull():
            return ausente
    except AttributeError:
        pass
    texto = str(valor).strip()
    return texto if texto else ausente


def _numero(valor, casas=4, unidade=""):
    if valor is None:
        return "—"
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return "—"
    if not math.isfinite(numero):
        return "—"
    texto = ("{:,.%df}" % casas).format(numero)
    texto = texto.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return "{} {}".format(texto, unidade).strip()


def _crs_legivel(crs):
    nome = crs.description()
    nome = re.sub(r"/ UTM zone ", "/ UTM ", nome)
    return "{} ({})".format(nome, crs.authid())


def _nome_projeto_amigavel(projeto):
    nome = _texto(projeto.title(), "")
    if not nome:
        nome = os.path.basename(projeto.fileName())
    return os.path.splitext(nome)[0] or "Projeto QGIS"


def _chave_resultado(item):
    return (
        str(item.get("fonte") or "").upper(),
        str(item.get("identificador") or "").casefold(),
        str(item.get("id_feicao") or ""),
    )


def _cor_adicional(indice):
    matiz = (indice * 0.618033988749895) % 1.0
    vermelho, verde, azul = colorsys.hsv_to_rgb(matiz, 0.38, 0.98)
    return QColor(
        round(vermelho * 255),
        round(verde * 255),
        round(azul * 255),
    )


def _preparar_resultados(resultados, municipios_ibge=None):
    ordenados = sorted(resultados, key=_chave_resultado)
    preparados = []
    for indice, item in enumerate(ordenados):
        numero = indice + 1
        cor = (
            QColor(_CORES_SET3[indice])
            if indice < len(_CORES_SET3)
            else _cor_adicional(indice - len(_CORES_SET3))
        )
        preparados.append(
            {
                "numero": numero,
                "rotulo_numero": "{:02d}".format(numero),
                "cor": cor,
                "padrao": (
                    "solid"
                    if indice < len(_CORES_SET3)
                    else _PADRAO_SET3[
                        (indice - len(_CORES_SET3))
                        % len(_PADRAO_SET3)
                    ]
                ),
                "item": item,
                "municipios_ibge": municipios_ibge or {},
            }
        )
    return preparados


def identificacoes_confrontantes(resultados):
    """Retorna número e cor estáveis para cada candidata do relatório."""
    return {
        _chave_resultado(registro["item"]): (
            registro["rotulo_numero"],
            registro["cor"].name(),
        )
        for registro in _preparar_resultados(resultados)
    }


def _rotulo_cadastral(item, campo, ausente=""):
    atributos = item.get("atributos") or {}
    if campo not in atributos:
        return ausente
    return _texto(atributos.get(campo), "")


def _municipio_legivel(
    fonte,
    atributos,
    municipios_ibge,
    incluir_codigo=False,
):
    campo = "municipio" if fonte == "CAR" else "municipio_id"
    valor = _texto((atributos or {}).get(campo), "—")
    if valor == "—":
        return valor
    nome = (municipios_ibge or {}).get(valor)
    if nome:
        return "{} ({})".format(nome, valor) if incluir_codigo else nome
    if valor.isdigit() and len(valor) == 7:
        return "Código IBGE {} (nome não resolvido)".format(valor)
    return valor


def _adicionar_label(
    layout,
    texto,
    x,
    y,
    largura,
    altura,
    fonte=None,
    cor=None,
    fundo=None,
    alinhamento_horizontal=Qt.AlignLeft,
    pagina=None,
    html_mode=False,
):
    label = QgsLayoutItemLabel(layout)
    if html_mode:
        label.setMode(QgsLayoutItemLabel.ModeHtml)
        texto = (
            '<div style="font-family:Arial; font-size:{}pt; color:{}; '
            'font-weight:{}; line-height:115%; white-space:normal;">'
            '{}</div>'
        ).format(
            (fonte or _FONTE_TEXTO).pointSize(),
            (cor or _COR_TEXTO).name(),
            "bold" if (fonte or _FONTE_TEXTO).bold() else "normal",
            texto,
        )
    label.setText(str(texto))
    label.setFont(fonte or _FONTE_TEXTO)
    label.setFontColor(cor or _COR_TEXTO)
    label.setHAlign(alinhamento_horizontal)
    label.setVAlign(Qt.AlignVCenter)
    label.setMargin(1.0)
    if fundo is not None:
        label.setBackgroundEnabled(True)
        label.setBackgroundColor(fundo)
    layout.addLayoutItem(label)
    deslocamento_y = pagina.pos().y() if pagina is not None else 0
    label.attemptMove(QgsLayoutPoint(x, y + deslocamento_y))
    label.attemptResize(QgsLayoutSize(largura, altura))
    return label


def _nova_pagina(layout):
    pagina = QgsLayoutItemPage(layout)
    pagina.setPageSize(QgsLayoutSize(297, 210))
    layout.pageCollection().addPage(pagina)
    return pagina


def _criar_camada_geometria(nome, geometria, crs, cor, padrao, origem=False):
    camada = QgsVectorLayer(
        "MultiPolygon?crs={}".format(crs.authid()),
        nome,
        "memory",
    )
    if not camada.isValid():
        raise RuntimeError(
            "Não foi possível criar a camada temporária do mapa: {}."
            .format(nome)
        )
    camada.dataProvider().addAttributes([])
    camada.updateFields()
    feicao = QgsFeature(camada.fields())
    feicao.setGeometry(geometria)
    if not camada.dataProvider().addFeatures([feicao])[0]:
        raise RuntimeError(
            "Não foi possível preparar a geometria temporária {}."
            .format(nome)
        )
    if origem:
        cor_contorno = _COR_DESTAQUE_ORIGEM.name()
        estilo = "no"
        largura = "0.7"
    else:
        cor_contorno = cor.darker(155).name()
        estilo = padrao
        largura = "0.5"
    simbolo = {
        "color": (
            "255,255,255,0"
            if origem
            else "{},{},{},105".format(
                cor.red(),
                cor.green(),
                cor.blue(),
            )
        ),
        "outline_color": cor_contorno,
        "outline_width": largura,
        "outline_width_unit": "MM",
        "style": estilo,
        "joinstyle": "round",
    }
    camada.renderer().setSymbol(QgsFillSymbol.createSimple(simbolo))
    camada.updateExtents()
    return camada


def _criar_camada_rotulos(registros, crs):
    camada = QgsVectorLayer(
        "Point?crs={}&field=numero:string".format(crs.authid()),
        "Números dos confrontantes",
        "memory",
    )
    if not camada.isValid():
        raise RuntimeError("Não foi possível criar os rótulos do mapa.")
    feicoes = []
    for numero, geometria in registros:
        if geometria is None or geometria.isNull() or geometria.isEmpty():
            continue
        ponto = geometria.pointOnSurface()
        if ponto.isNull() or ponto.isEmpty():
            continue
        feicao = QgsFeature(camada.fields())
        feicao.setGeometry(ponto)
        feicao.setAttribute("numero", "{:02d}".format(numero))
        feicoes.append(feicao)
    if feicoes:
        camada.dataProvider().addFeatures(feicoes)
    simbolo = camada.renderer().symbol()
    simbolo.setOpacity(0.0)

    configuracao = QgsPalLayerSettings()
    configuracao.fieldName = "numero"
    configuracao.isExpression = False
    configuracao.displayAll = True
    configuracao.obstacle = False
    formato = QgsTextFormat()
    formato.setFont(QFont("Arial", 9, QFont.Bold))
    formato.setSize(9)
    formato.setColor(QColor("#1F2933"))
    contorno = QgsTextBufferSettings()
    contorno.setEnabled(True)
    contorno.setSize(1.1)
    contorno.setColor(QColor("#FFFFFF"))
    formato.setBuffer(contorno)
    configuracao.setFormat(formato)
    camada.setLabeling(QgsVectorLayerSimpleLabeling(configuracao))
    camada.setLabelsEnabled(True)
    camada.updateExtents()
    return camada


def _crs_mapa_sirgas_utm(origem, projeto):
    geometria = origem.get("geometria")
    crs_origem = origem.get("crs")
    if (
        geometria is None
        or geometria.isNull()
        or geometria.isEmpty()
        or crs_origem is None
        or not crs_origem.isValid()
    ):
        raise ValueError(
            "Não foi possível determinar o SRC UTM sem uma geometria "
            "e um SRC de origem válidos."
        )
    centroide = QgsGeometry(geometria.centroid())
    crs_wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
    transformacao = QgsCoordinateTransform(
        crs_origem,
        crs_wgs84,
        projeto,
    )
    if (
        centroide.isNull()
        or centroide.isEmpty()
        or centroide.transform(transformacao)
        != Qgis.GeometryOperationResult.Success
    ):
        raise ValueError(
            "Não foi possível transformar o centroide da origem para "
            "EPSG:4326."
        )
    ponto = centroide.asPoint()
    longitude = ponto.x()
    latitude = ponto.y()
    if not (-180 <= longitude <= 180 and -80 <= latitude <= 84):
        raise ValueError("A origem está fora da área suportada por UTM.")
    if latitude >= 0:
        raise ValueError(
            "A origem está ao norte do equador; não é possível selecionar "
            "o SRC SIRGAS 2000 / UTM esperado para Santa Catarina."
        )
    zona = int((longitude + 180) // 6) + 1
    crs_destino = QgsCoordinateReferenceSystem(
        "EPSG:{}".format(31960 + zona)
    )
    if (
        not crs_destino.isValid()
        or crs_destino.isGeographic()
        or crs_destino.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError("O SRC SIRGAS 2000 / UTM selecionado é inválido.")
    return crs_destino


def _preparar_geometrias(preparados, origem, projeto):
    crs_destino = _crs_mapa_sirgas_utm(origem, projeto)

    camadas = []
    pontos_rotulo = []
    extensao = None
    transformacoes = {}

    def converter(geometria, crs_origem, descricao):
        if geometria is None or geometria.isNull() or geometria.isEmpty():
            return None, "geometria ausente ou vazia"
        if not geometria.isGeosValid():
            return None, "geometria inválida"
        if not crs_origem or not crs_origem.isValid():
            return None, "SRC de origem inválido"
        copia = QgsGeometry(geometria)
        if crs_origem != crs_destino:
            chave = crs_origem.authid()
            transformacao = transformacoes.get(chave)
            if transformacao is None:
                transformacao = QgsCoordinateTransform(
                    crs_origem,
                    crs_destino,
                    projeto,
                )
                transformacoes[chave] = transformacao
            resultado = copia.transform(transformacao)
            if resultado != Qgis.GeometryOperationResult.Success:
                raise ValueError(
                    "Falha ao transformar {} para {}.".format(
                        descricao,
                        crs_destino.authid(),
                    )
                )
        if copia.isNull() or copia.isEmpty():
            return None, "geometria vazia após transformação"
        return copia, None

    geometria_origem, erro = converter(
        origem.get("geometria"),
        origem.get("crs"),
        "a geometria de origem",
    )
    if erro:
        raise ValueError(
            "Não foi possível preparar a geometria de origem: {}."
            .format(erro)
        )
    camada_origem = _criar_camada_geometria(
        "Imóvel analisado",
        geometria_origem,
        crs_destino,
        _COR_DESTAQUE_ORIGEM,
        "solid",
        origem=True,
    )
    camadas.append(camada_origem)
    extensao = QgsRectangle(geometria_origem.boundingBox())

    for registro in preparados:
        item = registro["item"]
        if item.get("_erro_geometria_relatorio"):
            registro["erro_mapa"] = item[
                "_erro_geometria_relatorio"
            ]
            continue
        geometria, erro = converter(
            item.get("_geometria_relatorio"),
            item.get("_crs_relatorio"),
            "o confrontante {}".format(registro["rotulo_numero"]),
        )
        if erro:
            registro["erro_mapa"] = erro
            continue
        camada = _criar_camada_geometria(
            "Confrontante {}".format(registro["rotulo_numero"]),
            geometria,
            crs_destino,
            registro["cor"],
            registro["padrao"],
        )
        registro["geometria_mapa"] = geometria
        camadas.append(camada)
        pontos_rotulo.append((registro["numero"], geometria))
        extensao.combineExtentWith(geometria.boundingBox())

    camada_rotulos = _criar_camada_rotulos(pontos_rotulo, crs_destino)
    camadas.insert(0, camada_rotulos)
    if extensao.isEmpty():
        raise ValueError("Não foi possível calcular a extensão do mapa.")
    largura = max(extensao.width(), 1e-8)
    altura = max(extensao.height(), 1e-8)
    margem = max(largura, altura) * 0.06
    extensao.grow(margem)
    proporcao_mapa = 210.0 / 153.0
    proporcao_extensao = extensao.width() / max(extensao.height(), 1e-8)
    if proporcao_extensao < proporcao_mapa:
        largura_ajustada = extensao.height() * proporcao_mapa
        diferenca = (largura_ajustada - extensao.width()) / 2.0
        extensao.setXMinimum(extensao.xMinimum() - diferenca)
        extensao.setXMaximum(extensao.xMaximum() + diferenca)
    elif proporcao_extensao > proporcao_mapa:
        altura_ajustada = extensao.width() / proporcao_mapa
        diferenca = (altura_ajustada - extensao.height()) / 2.0
        extensao.setYMinimum(extensao.yMinimum() - diferenca)
        extensao.setYMaximum(extensao.yMaximum() + diferenca)
    return camadas, crs_destino, extensao


def _adicionar_cabecalho(layout, projeto, numero, total_paginas, titulo, pagina):
    _adicionar_label(
        layout,
        titulo,
        10,
        7,
        277,
        10,
        QFont("Arial", 15, QFont.Bold),
        pagina=pagina,
    )
    nome_projeto = _nome_projeto_amigavel(projeto)
    rodape_cabecalho = (
        "{}  |  Gerado em {}  |  Página {}/{}"
    ).format(
        nome_projeto,
        datetime.now().strftime("%d/%m/%Y %H:%M"),
        numero,
        total_paginas,
    )
    _adicionar_label(
        layout,
        rodape_cabecalho,
        10,
        19,
        277,
        6,
        _FONTE_SUBTITULO,
        _COR_SECUNDARIA,
        pagina=pagina,
    )


def _adicionar_mapa(layout, camadas, extensao, crs, pagina):
    mapa = QgsLayoutItemMap(layout)
    layout.addLayoutItem(mapa)
    mapa.attemptMove(QgsLayoutPoint(10, pagina.pos().y() + 46))
    mapa.attemptResize(QgsLayoutSize(210, 153))
    mapa.setCrs(crs)
    mapa.setLayers(camadas)
    mapa.setKeepLayerSet(True)
    mapa.setFrameEnabled(True)
    mapa.setFrameStrokeColor(QColor("#58666D"))
    mapa.setFrameStrokeWidth(QgsLayoutMeasurement(0.25))
    mapa.setBackgroundEnabled(True)
    mapa.setBackgroundColor(QColor("#F7F9FA"))
    mapa.zoomToExtent(extensao)
    return mapa


def _adicionar_legenda(layout, preparados, crs, pagina):
    _adicionar_label(
        layout,
        "LEGENDA",
        222,
        46,
        65,
        8,
        QFont("Arial", 10, QFont.Bold),
        pagina=pagina,
    )
    _adicionar_label(
        layout,
        "Origem — contorno escuro",
        222,
        56,
        65,
        9,
        _FONTE_SUBTITULO,
        pagina=pagina,
    )
    _adicionar_label(
        layout,
        _crs_legivel(crs),
        222,
        65,
        65,
        10,
        _FONTE_SUBTITULO,
        pagina=pagina,
    )
    y = 77
    max_itens = 12
    for registro in preparados[:max_itens]:
        _adicionar_label(
            layout,
            registro["rotulo_numero"],
            222,
            y,
            12,
            7,
            QFont("Arial", 7, QFont.Bold),
            fundo=registro["cor"],
            pagina=pagina,
            alinhamento_horizontal=Qt.AlignHCenter,
        )
        item = registro["item"]
        identificador = _texto(item.get("identificador"), "")
        identificador = textwrap.shorten(
            identificador,
            width=24,
            placeholder="…",
        )
        _adicionar_label(
            layout,
            "{} — {}".format(_texto(item.get("fonte")), identificador),
            236,
            y,
            51,
            7,
            QFont("Arial", 6),
            pagina=pagina,
        )
        y += 8
    if len(preparados) > max_itens:
        _adicionar_label(
            layout,
            "Demais números e cores estão identificados na tabela.",
            222,
            y,
            65,
            13,
            QFont("Arial", 6),
            pagina=pagina,
            html_mode=True,
        )
def _adicionar_escala_e_norte(layout, mapa, pagina):
    norte = QgsLayoutItemLabel(layout)
    norte.setText("N\n↑")
    norte.setFont(QFont("Arial", 12, QFont.Bold))
    norte.setFontColor(_COR_TEXTO)
    norte.setHAlign(Qt.AlignHCenter)
    norte.setVAlign(Qt.AlignVCenter)
    norte.setMargin(1)
    norte.setBackgroundEnabled(True)
    norte.setBackgroundColor(QColor(255, 255, 255, 220))
    layout.addLayoutItem(norte)
    norte.attemptMove(QgsLayoutPoint(204, pagina.pos().y() + 49))
    norte.attemptResize(QgsLayoutSize(8, 15))

    escala = QgsLayoutItemScaleBar(layout)
    escala.setStyle("Single Box")
    escala.setLinkedMap(mapa)
    escala.setSegmentSizeMode(Qgis.ScaleBarSegmentSizeMode.Fixed)
    largura_extensao_mapa = mapa.extent().width()
    fator_unidade = (
        1000.0
        if largura_extensao_mapa >= 10000
        else 1.0
    )
    unidades = (
        Qgis.DistanceUnit.Kilometers
        if fator_unidade == 1000.0
        else Qgis.DistanceUnit.Meters
    )
    alvo_segmento = (
        largura_extensao_mapa * 0.11 / fator_unidade
    )
    escala.setUnits(unidades)
    escala.setUnitsPerSegment(_comprimento_escala_legivel(alvo_segmento))
    escala.setNumberOfSegments(2)
    escala.setNumberOfSegmentsLeft(0)
    escala.setUnitLabel("km" if fator_unidade == 1000.0 else "m")
    escala.setHeight(3)
    escala.setFont(QFont("Arial", 8))
    escala.setFontColor(_COR_TEXTO)
    escala.setLineWidth(0.25)
    escala.setBackgroundEnabled(True)
    escala.setBackgroundColor(QColor(255, 255, 255, 235))
    layout.addLayoutItem(escala)
    escala.attemptMove(
        QgsLayoutPoint(
            mapa.pos().x() + 5,
            mapa.pos().y() + mapa.sizeWithUnits().height() - 15,
        )
    )
    escala.refresh()


def _comprimento_escala_legivel(valor_maximo):
    if not math.isfinite(valor_maximo) or valor_maximo <= 0:
        raise ValueError("Não foi possível calcular a escala gráfica.")
    potencia = 10 ** math.floor(math.log10(valor_maximo))
    normalizado = valor_maximo / potencia
    passo = 5 if normalizado >= 5 else 2 if normalizado >= 2 else 1
    return passo * potencia


def _valores_tabela(registro):
    item = registro["item"]
    return (
        registro["rotulo_numero"],
        _texto(item.get("fonte")),
        _rotulo_cadastral(item, "registro_matricula") or "—",
        _rotulo_cadastral(item, "nome_area") or "—",
        _rotulo_cadastral(item, "registro_cns") or "—",
        _municipio_legivel(
            item.get("fonte"),
            item.get("atributos"),
            registro.get("municipios_ibge"),
        ),
        _texto(item.get("tipo_relacao")),
        _numero(item.get("distancia_m"), 4, ""),
        _numero(item.get("extensao_compartilhada_m"), 4, ""),
    )


def _quebrar_celula(valor, largura):
    largura_caracteres = max(7, int(largura * 0.82))
    return textwrap.wrap(
        str(valor),
        width=largura_caracteres,
        break_long_words=True,
        break_on_hyphens=True,
    ) or [""]


def _altura_linha_tabela(registro, larguras):
    linhas = max(
        len(_quebrar_celula(valor, largura))
        for valor, largura in zip(_valores_tabela(registro), larguras)
    )
    return max(12, linhas * 4.2 + 3)


def _paginar_tabela(registros, larguras):
    paginas = []
    inicio = 0
    while inicio < len(registros):
        numero_pagina = len(paginas)
        topo = 51 if numero_pagina == 0 else 38
        espaco = 194 - topo - 10
        fim = inicio
        ocupado = 0
        while fim < len(registros):
            altura = _altura_linha_tabela(registros[fim], larguras)
            if ocupado + altura > espaco and fim > inicio:
                break
            if altura > espaco:
                raise ValueError(
                    "Um registro da tabela é extenso demais para caber "
                    "em uma página do relatório."
                )
            ocupado += altura
            fim += 1
        paginas.append((inicio, fim))
        inicio = fim
    return paginas or [(0, 0)]


def _adicionar_resumo_pagina(
    layout,
    preparados,
    origem,
    resultado,
    crs,
    pagina,
):
    contagens = {}
    for registro in preparados:
        relacao = _texto(
            registro["item"].get("tipo_relacao"),
            "Não informada",
        )
        contagens[relacao] = contagens.get(relacao, 0) + 1
    distribuicao = "; ".join(
        "{}: {}".format(nome, quantidade)
        for nome, quantidade in sorted(contagens.items())
    ) or "Nenhum possível confrontante retornado."
    _adicionar_label(
        layout,
        "{} possíveis confrontantes. {}".format(
            len(preparados),
            distribuicao,
        ),
        10,
        29,
        277,
        10,
        _FONTE_TEXTO,
        pagina=pagina,
        html_mode=True,
    )
    _adicionar_label(
        layout,
        "Mapa: {} | Dados: {}<br>Medições do motor: {} | Tolerância: {}"
        .format(
            html.escape(crs.authid()),
            html.escape(
                resultado.get("_crs_dados_relatorio", "não identificado")
            ),
            html.escape(
                resultado.get("crs_metrico", "não informado")
            ),
            _numero(resultado.get("tolerancia_m"), 1, "m"),
        ),
        10,
        40,
        277,
        10,
        _FONTE_SUBTITULO,
        _COR_SECUNDARIA,
        pagina=pagina,
        html_mode=True,
    )


def _adicionar_tabela_resultados(
    layout,
    registros,
    inicio,
    fim,
    pagina,
    primeiro,
):
    larguras = (15, 18, 27, 42, 24, 23, 52, 32, 34)
    cabecalhos = (
        "Nº / cor",
        "Fonte",
        "Matrícula",
        "Fazenda / denominação",
        "CNS cartório",
        "Município",
        "Relação espacial",
        "Distância (m)",
        "Limite (m)",
    )
    x_inicio = 10
    y_inicio = 51 if primeiro else 38
    altura_cabecalho = 10
    x = x_inicio
    for titulo, largura in zip(cabecalhos, larguras):
        _adicionar_label(
            layout,
            titulo,
            x,
            y_inicio,
            largura,
            altura_cabecalho,
            QFont("Arial", 7, QFont.Bold),
            QColor("#FFFFFF"),
            QColor("#394A52"),
            pagina=pagina,
            html_mode=True,
        )
        x += largura

    y = y_inicio + altura_cabecalho
    for indice in range(inicio, fim):
        registro = registros[indice]
        valores = _valores_tabela(registro)
        altura_linha = _altura_linha_tabela(registro, larguras)
        x = x_inicio
        fundo = QColor("#F1F4F5" if indice % 2 == 0 else "#FFFFFF")
        for coluna, (valor, largura) in enumerate(zip(valores, larguras)):
            celula_fundo = (
                QColor(registro["cor"])
                if coluna == 0
                else fundo
            )
            texto = "<br>".join(
                html.escape(linha)
                for linha in _quebrar_celula(valor or "—", largura)
            )
            if coluna == 0:
                texto = "<b>{}</b>".format(texto)
            _adicionar_label(
                layout,
                texto,
                x,
                y,
                largura,
                altura_linha,
                _FONTE_TABELA,
                _COR_TEXTO,
                celula_fundo,
                pagina=pagina,
                html_mode=True,
            )
            x += largura
        y += altura_linha

def _adicionar_identificadores(
    layout,
    segmentos,
    origem,
    inicio,
    fim,
    pagina,
    resultado,
    crs,
    ultima_pagina,
    mostrar_origem,
):
    _adicionar_label(
        layout,
        "Identificação completa e dados cadastrais",
        10,
        29,
        277,
        9,
        QFont("Arial", 10, QFont.Bold),
        pagina=pagina,
    )
    y = 39
    if mostrar_origem:
        atributos_origem = origem.get("atributos") or {}
        area_origem = (
            "num_area"
            if origem.get("fonte") == "CAR"
            else "area_hectares"
        )
        texto_origem = (
            "Origem {} — identificador completo: {} — Município: {} — "
            "Área: {} ha".format(
                _texto(origem.get("fonte")),
                _texto(origem.get("identificador")),
                _municipio_legivel(
                    origem.get("fonte"),
                    atributos_origem,
                    resultado.get("municipios_ibge"),
                    incluir_codigo=True,
                ),
                _texto(atributos_origem.get(area_origem), "—"),
            )
        )
        linhas_origem = textwrap.wrap(
            texto_origem,
            width=165,
            break_long_words=True,
            break_on_hyphens=True,
        ) or [""]
        altura_origem = max(10, len(linhas_origem) * 4.0 + 2)
        _adicionar_label(
            layout,
            "<br>".join(html.escape(linha) for linha in linhas_origem),
            10,
            y,
            277,
            altura_origem,
            _FONTE_TABELA,
            pagina=pagina,
            html_mode=True,
        )
        y += altura_origem + 3
    else:
        _adicionar_label(
            layout,
            "Identificadores completos — continuação",
            10,
            y,
            277,
            9,
            QFont("Arial", 10, QFont.Bold),
            pagina=pagina,
        )
        y += 12
    for segmento in segmentos[inicio:fim]:
        _adicionar_label(
            layout,
            segmento["html"],
            10,
            y,
            277,
            segmento["altura"],
            _FONTE_TABELA,
            fundo=QColor(
                "#F1F4F5"
                if segmento["numero"] % 2
                else "#FFFFFF"
            ),
            pagina=pagina,
            html_mode=True,
        )
        y += segmento["altura"] + 2
    if not segmentos:
        _adicionar_label(
            layout,
            "Nenhum resultado cadastral para detalhar.",
            10,
            55,
            277,
            10,
            _FONTE_TEXTO,
            pagina=pagina,
        )
    if ultima_pagina:
        _adicionar_metodologia(
            layout,
            resultado,
            crs,
            pagina,
            174 if segmentos else 78,
        )


def _preparar_detalhes(preparados, resultado):
    segmentos = []
    for registro in preparados:
        item = registro["item"]
        atributos = item.get("atributos") or {}
        campos = (
            ("Código do imóvel rural", "codigo_imovel"),
            ("Município", "municipio" if item.get("fonte") == "CAR"
             else "municipio_id"),
            ("Área (ha)", "num_area" if item.get("fonte") == "CAR"
             else "area_hectares"),
            ("Status", "ind_status" if item.get("fonte") == "CAR"
             else "status"),
        )
        complementares_lista = []
        for rotulo, campo in campos:
            if campo not in atributos:
                continue
            valor = (
                _municipio_legivel(
                    item.get("fonte"),
                    atributos,
                    resultado.get("municipios_ibge"),
                    incluir_codigo=True,
                )
                if rotulo == "Município"
                else _texto(atributos.get(campo), "—")
            )
            complementares_lista.append("{}: {}".format(rotulo, valor))
        complementares = "; ".join(complementares_lista)
        erro_mapa = registro.get("erro_mapa")
        if erro_mapa:
            complementares += (
                "; Geometria não exibida no mapa: {}".format(erro_mapa)
            )
        linhas = [
            "{} — {} — {}".format(
                registro["rotulo_numero"],
                _texto(item.get("fonte")),
                _texto(item.get("identificador")),
            ),
        ]
        if complementares:
            linhas.append(complementares)
        linhas_quebradas = []
        for linha in linhas:
            linhas_quebradas.extend(
                textwrap.wrap(
                    linha,
                    width=165,
                    break_long_words=True,
                    break_on_hyphens=True,
                ) or [""]
            )
        cabecalho = linhas_quebradas[0]
        corpo = linhas_quebradas[1:]
        partes = []
        while corpo:
            maximo_corpo = 23 if partes else 24
            partes.append(corpo[:maximo_corpo])
            corpo = corpo[maximo_corpo:]
        if not partes:
            partes = [[]]
        for indice, parte in enumerate(partes):
            conteudo = [cabecalho]
            if indice:
                conteudo.append("(continuação)")
            conteudo.extend(parte)
            linhas_html = [
                "<b>{}</b>".format(html.escape(conteudo[0]))
            ]
            linhas_html.extend(
                html.escape(linha)
                for linha in conteudo[1:]
            )
            segmentos.append(
                {
                    "numero": registro["numero"],
                    "html": "<br>".join(linhas_html),
                    "altura": max(20, len(conteudo) * 3.8 + 3),
                }
            )
    return segmentos


def _paginar_detalhes(segmentos):
    paginas = []
    inicio = 0
    capacidade = 116
    while inicio < len(segmentos):
        fim = inicio
        ocupado = 0
        while fim < len(segmentos):
            altura = segmentos[fim]["altura"] + 2
            if ocupado + altura > capacidade and fim > inicio:
                break
            if altura > capacidade:
                raise ValueError(
                    "Um bloco cadastral excede a área disponível da "
                    "página de detalhes."
                )
            ocupado += altura
            fim += 1
        paginas.append((inicio, fim))
        inicio = fim
    return paginas


def _adicionar_metodologia(layout, resultado, crs, pagina, y):
    texto = (
        "<b>Fontes e metodologia</b><br>"
        "GeoPackage CAR AREA_IMOVEL e SIGEF_PARCELAS_SC, conforme as "
        "fontes locais consultadas. CRS do mapa: {}. CRS dos dados: {}. "
        "CRS métrico informado pelo motor: {}. Tolerância: {}.<br>"
        "<b>Limitações</b><br>"
        "Limite compartilhado, contato pontual, proximidade e "
        "sobreposição são relações geométricas distintas. Proximidade "
        "não comprova confrontação. Este relatório não constitui "
        "certificação, prova de domínio ou confirmação jurídica."
    ).format(
        html.escape(crs.authid()),
        html.escape(
            resultado.get("_crs_dados_relatorio", "não identificado")
        ),
        html.escape(resultado.get("crs_metrico", "não informado")),
        _numero(resultado.get("tolerancia_m"), 1, "m"),
    )
    _adicionar_label(
        layout,
        texto,
        10,
        y,
        277,
        32,
        _FONTE_TABELA,
        pagina=pagina,
        html_mode=True,
    )


def gerar_relatorio_confrontantes_pdf(
    caminho,
    resultado,
    origem,
    projeto=None,
):
    """Gera PDF cartográfico a partir dos resultados já calculados."""
    if not caminho or not os.path.splitext(caminho)[1]:
        raise ValueError("Informe um caminho de saída PDF válido.")
    if not isinstance(resultado, dict) or not isinstance(origem, dict):
        raise ValueError("Os dados da análise ou da origem são inválidos.")
    resultados = resultado.get("resultados")
    if not isinstance(resultados, list):
        raise ValueError("O resultado não contém uma lista de candidatas.")
    projeto = projeto or QgsProject.instance()
    resultado_pdf = dict(resultado)
    municipios_ibge = resultado_pdf.get("municipios_ibge") or {}
    if not isinstance(municipios_ibge, dict):
        raise ValueError("A tabela de municípios IBGE precisa ser um mapa.")
    resultado_pdf["municipios_ibge"] = municipios_ibge
    preparados = _preparar_resultados(resultados, municipios_ibge)
    crs_dados = set()
    crs_origem = origem.get("crs")
    if crs_origem is not None and crs_origem.isValid():
        crs_dados.add(crs_origem.authid())
    for item in resultados:
        crs_item = item.get("_crs_relatorio")
        if crs_item is not None and crs_item.isValid():
            crs_dados.add(crs_item.authid())
    resultado_pdf["_crs_dados_relatorio"] = (
        ", ".join(sorted(crs_dados)) or "não identificado"
    )
    camadas, crs, extensao = _preparar_geometrias(
        preparados,
        origem,
        projeto,
    )

    layout = QgsPrintLayout(projeto)
    layout.initializeDefaults()
    pagina_inicial = layout.pageCollection().page(0)
    if pagina_inicial is None:
        raise RuntimeError("Não foi possível preparar a página do relatório.")
    pagina_inicial.setPageSize(QgsLayoutSize(297, 210))

    larguras_tabela = (15, 18, 27, 42, 24, 23, 52, 32, 34)
    paginas_tabela = _paginar_tabela(preparados, larguras_tabela)
    segmentos_detalhes = _preparar_detalhes(
        preparados,
        resultado_pdf,
    )
    paginas_detalhes = _paginar_detalhes(segmentos_detalhes)
    total_paginas = 1 + len(paginas_tabela) + len(paginas_detalhes)

    _adicionar_cabecalho(
        layout,
        projeto,
        1,
        total_paginas,
        "GeoRuralSC — Análise de Confrontantes",
        pagina_inicial,
    )
    atributos_origem = origem.get("atributos") or {}
    area_campo = "num_area" if origem.get("fonte") == "CAR" else "area_hectares"
    campos_cadastrais = []
    for rotulo, campo in (
        ("Matrícula", "registro_matricula"),
        ("Denominação", "nome_area"),
        ("CNS", "registro_cns"),
    ):
        valor = _rotulo_cadastral(
            {"atributos": atributos_origem},
            campo,
            "",
        )
        if valor:
            campos_cadastrais.append("{}: {}".format(rotulo, valor))
    identificacao_origem = (
        "<b>Origem:</b> {} | <b>Município:</b> {} | <b>Área:</b> {} ha"
    ).format(
        html.escape(_texto(origem.get("fonte"))),
        html.escape(
            _municipio_legivel(
                origem.get("fonte"),
                atributos_origem,
                municipios_ibge,
            )
        ),
        html.escape(_texto(atributos_origem.get(area_campo), "—")),
    )
    if campos_cadastrais:
        identificacao_origem += "<br>" + html.escape(
            " | ".join(campos_cadastrais)
        )
    _adicionar_label(
        layout,
        identificacao_origem,
        10,
        29,
        277,
        15,
        _FONTE_TEXTO,
        pagina=pagina_inicial,
        html_mode=True,
    )
    mapa = _adicionar_mapa(
        layout,
        camadas,
        extensao,
        crs,
        pagina_inicial,
    )
    _adicionar_legenda(
        layout,
        preparados,
        crs,
        pagina_inicial,
    )
    _adicionar_escala_e_norte(layout, mapa, pagina_inicial)

    pagina_atual = 1
    for pagina_indice, (inicio, fim) in enumerate(paginas_tabela):
        pagina_atual += 1
        pagina = _nova_pagina(layout)
        primeiro = pagina_indice == 0
        _adicionar_cabecalho(
            layout,
            projeto,
            pagina_atual,
            total_paginas,
            (
                "GeoRuralSC — Resumo e resultados"
                if primeiro
                else "GeoRuralSC — Resultados (continuação)"
            ),
            pagina,
        )
        if primeiro:
            _adicionar_resumo_pagina(
                layout,
                preparados,
                origem,
                resultado_pdf,
                crs,
                pagina,
            )
        else:
            _adicionar_label(
                layout,
                "Resultados da análise — continuação",
                10,
                28,
                277,
                8,
                QFont("Arial", 10, QFont.Bold),
                pagina=pagina,
            )
        _adicionar_tabela_resultados(
            layout,
            preparados,
            inicio,
            fim,
            pagina,
            primeiro,
        )
        if not preparados:
            _adicionar_label(
                layout,
                "A análise foi concluída sem possíveis confrontantes.",
                10,
                65,
                277,
                12,
                _FONTE_TEXTO,
                pagina=pagina,
            )
            _adicionar_metodologia(
                layout,
                resultado_pdf,
                crs,
                pagina,
                92,
            )

    for pagina_indice, (inicio, fim) in enumerate(paginas_detalhes):
        pagina_atual += 1
        pagina = _nova_pagina(layout)
        _adicionar_cabecalho(
            layout,
            projeto,
            pagina_atual,
            total_paginas,
            "GeoRuralSC — Identificação complementar",
            pagina,
        )
        _adicionar_identificadores(
            layout,
            segmentos_detalhes,
            origem,
            inicio,
            fim,
            pagina,
            resultado_pdf,
            crs,
            pagina_indice == len(paginas_detalhes) - 1,
            pagina_indice == 0,
        )

    exportador = QgsLayoutExporter(layout)
    configuracoes = QgsLayoutExporter.PdfExportSettings()
    configuracoes.dpi = 180
    configuracoes.rasterizeWholeImage = False
    configuracoes.forceVectorOutput = False
    configuracoes.textRenderFormat = Qgis.TextRenderFormat.AlwaysText
    resultado_exportacao = exportador.exportToPdf(caminho, configuracoes)
    if resultado_exportacao != QgsLayoutExporter.Success:
        mensagens = {
            QgsLayoutExporter.FileError: "erro ao gravar o arquivo",
            QgsLayoutExporter.MemoryError: "memória insuficiente",
            QgsLayoutExporter.PrintError: "erro ao renderizar o layout",
            QgsLayoutExporter.SvgLayerError: "erro ao renderizar camadas",
        }
        raise RuntimeError(
            "A exportação PDF falhou: {} (código {}).".format(
                mensagens.get(resultado_exportacao, "erro desconhecido"),
                resultado_exportacao,
            )
        )
    if not os.path.isfile(caminho) or os.path.getsize(caminho) == 0:
        raise RuntimeError(
            "O QGIS informou exportação concluída, mas o PDF não foi "
            "gerado."
        )
    return {
        "caminho": caminho,
        "paginas": layout.pageCollection().pageCount(),
        "resultados": len(preparados),
        "crs": crs.authid(),
    }
