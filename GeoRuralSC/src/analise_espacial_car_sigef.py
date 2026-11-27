from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCsException,
    QgsFeature,
    QgsFeatureRequest,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.gui import QgsMapToolIdentify, QgsRubberBand


_CRS_SIGEF = QgsCoordinateReferenceSystem("EPSG:4674")
_CRS_WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
_ATRIBUTOS_SIGEF = ("parcela_codigo", "status", "municipio_id")


class _GeometriaNulaOuVazia(ValueError):
    pass


class _FalhaTransformacao(ValueError):
    pass


def _transformar_geometria(geometria, transformacao, descricao):
    if geometria is None or geometria.isNull() or geometria.isEmpty():
        raise _GeometriaNulaOuVazia(
            "A geometria {} é nula ou vazia antes da transformação."
            .format(descricao)
        )
    copia = QgsGeometry(geometria)
    resultado = copia.transform(transformacao)
    if resultado not in (
        Qgis.GeometryOperationResult.Success,
        Qgis.GeometryOperationResult.NothingHappened,
    ):
        raise _FalhaTransformacao(
            "Não foi possível transformar a geometria {}.".format(
                descricao
            )
        )
    if copia.isNull() or copia.isEmpty():
        raise _GeometriaNulaOuVazia(
            "A geometria {} ficou vazia após a transformação.".format(
                descricao
            )
        )
    return copia


def _codigo_utm(geometria_4674, contexto):
    centroide = geometria_4674.centroid()
    if centroide.isNull() or centroide.isEmpty():
        raise ValueError(
            "Não foi possível determinar a localização do imóvel CAR."
        )
    para_wgs84 = QgsCoordinateTransform(
        _CRS_SIGEF,
        _CRS_WGS84,
        contexto,
    )
    centroide_wgs84 = _transformar_geometria(
        centroide,
        para_wgs84,
        "do centroide do imóvel",
    )
    ponto = centroide_wgs84.asPoint()
    longitude = ponto.x()
    latitude = ponto.y()
    if not (-180 <= longitude <= 180 and -80 <= latitude <= 84):
        raise ValueError(
            "A posição do imóvel está fora da área suportada por UTM."
        )
    zona = int((longitude + 180) // 6) + 1
    if latitude >= 0:
        raise ValueError(
            "A consulta espera imóveis em Santa Catarina, ao sul do "
            "equador."
        )
    codigo_epsg = 31960 + zona
    crs_utm = QgsCoordinateReferenceSystem(
        "EPSG:{}".format(codigo_epsg)
    )
    if not crs_utm.isValid():
        raise ValueError(
            "Não foi possível criar o SRC UTM EPSG:{}.".format(
                codigo_epsg
            )
        )
    if (
        crs_utm.isGeographic()
        or crs_utm.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError(
            "O SRC de área {} não é projetado em metros.".format(
                crs_utm.authid()
            )
        )
    return crs_utm


def _dimensao_maxima(geometria):
    if geometria.isNull() or geometria.isEmpty():
        return -1
    tipo = QgsWkbTypes.geometryType(geometria.wkbType())
    if tipo == Qgis.GeometryType.Polygon:
        return 2
    if tipo == Qgis.GeometryType.Line:
        return 1
    if tipo == Qgis.GeometryType.Point:
        return 0
    partes = geometria.asGeometryCollection()
    return max(
        (_dimensao_maxima(parte) for parte in partes),
        default=-1,
    )


def _partes_poligonais(geometria):
    if geometria.isNull() or geometria.isEmpty():
        return []
    if (
        QgsWkbTypes.geometryType(geometria.wkbType())
        == Qgis.GeometryType.Polygon
    ):
        return [QgsGeometry(geometria)]
    partes = geometria.asGeometryCollection()
    poligonos = []
    for parte in partes:
        poligonos.extend(_partes_poligonais(parte))
    return poligonos


def _unir_geometrias(geometrias):
    """Une polígonos válidos sem alterar as geometrias de origem."""

    uniao = None
    for geometria in geometrias:
        if uniao is None:
            uniao = QgsGeometry(geometria)
            continue
        uniao = uniao.combine(geometria)
        if uniao.isNull() or uniao.isEmpty() or not uniao.isGeosValid():
            raise ValueError(
                "A união geométrica não produziu resultado válido."
            )
    if uniao is not None and not uniao.isGeosValid():
        raise ValueError("A união geométrica não é válida.")
    return uniao


class AnalisadorEspacialCAR_SIGEF:
    """Consulta interseções sem alterar subsets ou estilos do projeto."""

    def __init__(self, camada_sigef):
        if not isinstance(camada_sigef, QgsVectorLayer):
            raise ValueError("A camada SIGEF não está disponível.")
        if not camada_sigef.isValid():
            raise ValueError("A camada SIGEF não está válida.")
        if camada_sigef.crs().authid() != _CRS_SIGEF.authid():
            raise ValueError(
                "A camada SIGEF precisa estar em EPSG:4674."
            )

        self.camada_sigef = QgsVectorLayer(
            camada_sigef.source(),
            "SIGEF — consulta espacial GeoCAR",
            "ogr",
        )
        if not self.camada_sigef.isValid():
            raise RuntimeError(
                "Não foi possível abrir uma fonte SIGEF independente "
                "para a consulta espacial."
            )
        ausentes = [
            campo
            for campo in _ATRIBUTOS_SIGEF
            if self.camada_sigef.fields().indexFromName(campo) == -1
        ]
        if ausentes:
            raise ValueError(
                "Campo(s) necessário(s) ausente(s) na camada SIGEF: {}."
                .format(", ".join(ausentes))
            )

    def consultar(self, feicao_car, camada_car, codigo_municipio):
        if (
            not isinstance(camada_car, QgsVectorLayer)
            or not camada_car.isValid()
        ):
            raise ValueError("A camada CAR não está disponível.")
        if not camada_car.crs().isValid():
            raise ValueError("O SRC da camada CAR não está válido.")
        if not isinstance(feicao_car, QgsFeature):
            raise ValueError("Nenhum imóvel CAR foi selecionado.")
        if camada_car.fields().indexFromName("cod_imovel") == -1:
            raise ValueError(
                "A camada CAR não contém o identificador 'cod_imovel'."
            )
        try:
            codigo = str(codigo_municipio)
            if (
                len(codigo) != 7
                or not codigo.isascii()
                or not codigo.isdigit()
            ):
                raise ValueError
            codigo_numerico = int(codigo)
        except (TypeError, ValueError):
            raise ValueError(
                "O código municipal IBGE selecionado é inválido."
            ) from None

        identificador_car = feicao_car.attribute("cod_imovel")

        def registrar_falha_car(etapa, erro):
            print(
                "GeoCAR - SC | Análise CAR × SIGEF | feição CAR {} "
                "| cod_imovel={!r} | etapa: {} | {}".format(
                    feicao_car.id(),
                    identificador_car,
                    etapa,
                    erro,
                )
            )

        try:
            geometria_car = feicao_car.geometry()
        except (RuntimeError, TypeError, ValueError) as erro:
            registrar_falha_car("leitura da geometria CAR", erro)
            raise ValueError(
                "Falha ao ler a geometria do imóvel CAR: {}.".format(erro)
            ) from erro
        if (
            geometria_car is None
            or geometria_car.isNull()
            or geometria_car.isEmpty()
        ):
            mensagem = "A geometria CAR é nula ou vazia."
            registrar_falha_car("geometria CAR nula ou vazia", mensagem)
            raise ValueError(mensagem)
        if not geometria_car.isGeosValid():
            mensagem = (
                "A geometria CAR é inválida; não foi corrigida "
                "automaticamente."
            )
            registrar_falha_car("geometria CAR inválida", mensagem)
            raise ValueError(mensagem)

        projeto = QgsProject.instance()
        contexto = projeto.transformContext()
        car_para_sigef = QgsCoordinateTransform(
            camada_car.crs(),
            _CRS_SIGEF,
            contexto,
        )
        try:
            car_4674 = _transformar_geometria(
                geometria_car,
                car_para_sigef,
                "do imóvel CAR para EPSG:4674",
            )
        except _GeometriaNulaOuVazia as erro:
            registrar_falha_car(
                "geometria CAR nula ou vazia durante transformação",
                erro,
            )
            raise ValueError(
                "A geometria CAR ficou nula ou vazia durante a "
                "transformação: {}.".format(erro)
            ) from erro
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            registrar_falha_car(
                "transformação de coordenadas para EPSG:4674",
                erro,
            )
            raise ValueError(
                "Falha na transformação de coordenadas da geometria CAR: "
                "{}.".format(erro)
            ) from erro
        if not car_4674.isGeosValid():
            mensagem = (
                "A geometria CAR ficou inválida após a transformação "
                "para EPSG:4674."
            )
            registrar_falha_car(
                "validade da geometria CAR transformada",
                mensagem,
            )
            raise ValueError(mensagem)

        try:
            crs_utm = _codigo_utm(car_4674, contexto)
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            registrar_falha_car("seleção do SRC métrico UTM", erro)
            raise ValueError(
                "Falha ao determinar o SRC métrico do imóvel CAR: {}."
                .format(erro)
            ) from erro
        para_utm = QgsCoordinateTransform(
            _CRS_SIGEF,
            crs_utm,
            contexto,
        )
        try:
            car_utm = _transformar_geometria(
                car_4674,
                para_utm,
                "do imóvel CAR para {}".format(crs_utm.authid()),
            )
        except _GeometriaNulaOuVazia as erro:
            registrar_falha_car(
                "geometria CAR nula ou vazia durante transformação para "
                "área",
                erro,
            )
            raise ValueError(
                "A geometria CAR ficou nula ou vazia durante a "
                "transformação para área: {}.".format(erro)
            ) from erro
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            registrar_falha_car(
                "transformação de coordenadas para {}".format(
                    crs_utm.authid()
                ),
                erro,
            )
            raise ValueError(
                "Falha na transformação da geometria CAR para {}: {}."
                .format(crs_utm.authid(), erro)
            ) from erro
        if not car_utm.isGeosValid():
            mensagem = (
                "A geometria CAR ficou inválida após transformação para "
                "{}.".format(crs_utm.authid())
            )
            registrar_falha_car(
                "validade da geometria CAR transformada para área",
                mensagem,
            )
            raise ValueError(mensagem)
        area_car = car_utm.area()
        if area_car <= 0:
            mensagem = "A área projetada do imóvel CAR não é positiva."
            registrar_falha_car("cálculo da área CAR", mensagem)
            raise ValueError(mensagem)

        extensao = QgsRectangle(car_4674.boundingBox())
        requisicao = QgsFeatureRequest()
        # A fonte SIGEF também está em EPSG:4674; o OGR pode usar o RTree.
        requisicao.setFilterRect(extensao)
        requisicao.setFilterExpression(
            '"municipio_id" = {}'.format(codigo_numerico)
        )
        requisicao.setSubsetOfAttributes(
            list(_ATRIBUTOS_SIGEF),
            self.camada_sigef.fields(),
        )

        resultados = []
        geometrias_cobertura_utm = []
        parcelas_cobertura = []
        candidatas_examinadas = 0
        candidatas_falharam = 0
        intersecoes_area = 0
        contatos_lineares = 0
        contatos_pontuais = 0
        falhas_por_etapa = {}
        geometrias_invalidas = 0
        falhas_geometricas = 0
        sigef_para_sigef = QgsCoordinateTransform(
            self.camada_sigef.crs(),
            _CRS_SIGEF,
            contexto,
        )

        def registrar_falha_sigef(parcela, etapa, erro):
            nonlocal candidatas_falharam
            candidatas_falharam += 1
            falhas_por_etapa[etapa] = falhas_por_etapa.get(etapa, 0) + 1
            codigo_parcela = parcela.attribute("parcela_codigo")
            print(
                "GeoCAR - SC | Análise CAR × SIGEF | parcela_codigo={!r} "
                "| feição SIGEF {} | etapa: {} | {}".format(
                    codigo_parcela,
                    parcela.id(),
                    etapa,
                    erro,
                )
            )

        for parcela in self.camada_sigef.getFeatures(requisicao):
            try:
                candidatas_examinadas += 1
                geometria_sigef = parcela.geometry()
            except (RuntimeError, TypeError, ValueError) as erro:
                registrar_falha_sigef(
                    parcela,
                    "leitura da geometria SIGEF",
                    erro,
                )
                continue
            if (
                geometria_sigef is None
                or geometria_sigef.isNull()
                or geometria_sigef.isEmpty()
            ):
                registrar_falha_sigef(
                    parcela,
                    "geometria SIGEF nula ou vazia",
                    "a feição candidata não contém geometria utilizável",
                )
                continue
            if not geometria_sigef.isGeosValid():
                geometrias_invalidas += 1
                registrar_falha_sigef(
                    parcela,
                    "geometria SIGEF inválida",
                    "a geometria original não foi corrigida",
                )
                continue

            try:
                geometria_4674 = _transformar_geometria(
                    geometria_sigef,
                    sigef_para_sigef,
                    "da parcela SIGEF {}".format(parcela.id()),
                )
            except _GeometriaNulaOuVazia as erro:
                registrar_falha_sigef(
                    parcela,
                    "geometria SIGEF nula ou vazia após transformação",
                    erro,
                )
                continue
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                registrar_falha_sigef(
                    parcela,
                    "transformação de coordenadas da geometria SIGEF",
                    erro,
                )
                continue
            if not geometria_4674.isGeosValid():
                registrar_falha_sigef(
                    parcela,
                    "validade da geometria SIGEF transformada",
                    "a transformação para EPSG:4674 produziu geometria inválida",
                )
                continue

            try:
                if not car_4674.intersects(geometria_4674):
                    continue
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                registrar_falha_sigef(
                    parcela,
                    "teste preliminar de interseção",
                    erro,
                )
                continue
            try:
                intersecao = car_4674.intersection(geometria_4674)
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "cálculo da interseção",
                    erro,
                )
                continue
            if intersecao is None or intersecao.isNull() or intersecao.isEmpty():
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "geometria de interseção nula ou vazia",
                    "a operação retornou resultado sem geometria",
                )
                continue
            if not intersecao.isGeosValid():
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "geometria de interseção inválida",
                    "o resultado não passou na validação GEOS",
                )
                continue
            try:
                dimensao = _dimensao_maxima(intersecao)
                partes_poligonais = _partes_poligonais(intersecao)
            except (RuntimeError, TypeError, ValueError) as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "classificação da geometria de interseção",
                    erro,
                )
                continue

            try:
                intersecao_utm = _transformar_geometria(
                    intersecao,
                    para_utm,
                    "da interseção com a parcela SIGEF {}".format(
                        parcela.id()
                    ),
                )
            except _GeometriaNulaOuVazia as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "geometria de interseção nula ou vazia após transformação",
                    erro,
                )
                continue
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "transformação de coordenadas da interseção",
                    erro,
                )
                continue
            if not intersecao_utm.isGeosValid():
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "validade da interseção transformada para área",
                    "a geometria em {} ficou inválida".format(
                        crs_utm.authid()
                    ),
                )
                continue

            try:
                partes_poligonais_utm = [
                    _transformar_geometria(
                        parte,
                        para_utm,
                        "da porção de área da parcela SIGEF {}".format(
                            parcela.id()
                        ),
                    )
                    for parte in partes_poligonais
                ]
            except _GeometriaNulaOuVazia as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "geometria de área nula ou vazia após transformação",
                    erro,
                )
                continue
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "transformação de coordenadas das partes de área",
                    erro,
                )
                continue
            try:
                uniao_intersecao = _unir_geometrias(
                    partes_poligonais_utm
                )
            except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "união das partes da interseção",
                    erro,
                )
                continue
            area_intersecao = (
                uniao_intersecao.area()
                if uniao_intersecao is not None
                else 0.0
            )
            if area_intersecao > 0:
                tipo_relacao = "Interseção com área positiva"
                percentual_car = area_intersecao / area_car * 100.0
                geometrias_cobertura_utm.append(uniao_intersecao)
                parcelas_cobertura.append(
                    parcela.attribute("parcela_codigo")
                )
                intersecoes_area += 1
            elif dimensao == 1:
                tipo_relacao = "Contato linear (sem área)"
                percentual_car = 0.0
                contatos_lineares += 1
            elif dimensao == 0:
                tipo_relacao = "Contato pontual (sem área)"
                percentual_car = 0.0
                contatos_pontuais += 1
            else:
                falhas_geometricas += 1
                registrar_falha_sigef(
                    parcela,
                    "classificação da dimensão da interseção",
                    "não foi possível classificar a relação com segurança",
                )
                continue

            codigo_parcela = parcela.attribute("parcela_codigo")
            status = parcela.attribute("status")
            resultados.append(
                {
                    "parcela_codigo": codigo_parcela,
                    "status": status,
                    "tipo_relacao": tipo_relacao,
                    "area_intersecao_m2": area_intersecao,
                    "area_intersecao_ha": area_intersecao / 10000.0,
                    "percentual_car": percentual_car,
                    "identificador_car": identificador_car,
                    "geometria_parcela": QgsGeometry(geometria_4674),
                    "geometria_intersecao": QgsGeometry(intersecao),
                }
            )

        cobertura_area_m2 = None
        cobertura_percentual = None
        uniao_falhou = False
        falha_uniao_total = None
        if not candidatas_falharam:
            try:
                geometria_coberta = _unir_geometrias(
                    geometrias_cobertura_utm
                )
                cobertura_area_m2 = (
                    geometria_coberta.area()
                    if geometria_coberta is not None
                    else 0.0
                )
                tolerancia_area = max(area_car * 1e-10, 1e-6)
                if cobertura_area_m2 > area_car + tolerancia_area:
                    raise ValueError(
                        "A área da união excedeu a área geométrica do "
                        "imóvel além da tolerância numérica."
                    )
                cobertura_percentual = (
                    cobertura_area_m2 / area_car * 100.0
                )
            except (
                QgsCsException,
                RuntimeError,
                TypeError,
                ValueError,
            ) as erro:
                cobertura_area_m2 = None
                cobertura_percentual = None
                uniao_falhou = True
                falha_uniao_total = str(erro)
                print(
                    "GeoCAR - SC | Análise CAR × SIGEF | parcelas "
                    "participantes={!r} | etapa: união da cobertura total "
                    "| {}".format(parcelas_cobertura, erro)
                )

        resultados.sort(
            key=lambda item: (
                str(item["parcela_codigo"] or "").casefold(),
                str(item["status"] or "").casefold(),
            )
        )
        return {
            "resultados": resultados,
            "area_car_m2": area_car,
            "area_car_ha": area_car / 10000.0,
            "crs_area": crs_utm.authid(),
            "cobertura_area_m2": cobertura_area_m2,
            "cobertura_area_ha": (
                cobertura_area_m2 / 10000.0
                if cobertura_area_m2 is not None
                else None
            ),
            "cobertura_percentual": cobertura_percentual,
            "cobertura_confiavel": (
                cobertura_area_m2 is not None
                and not uniao_falhou
                and not candidatas_falharam
            ),
            "falha_uniao": uniao_falhou,
            "falha_uniao_total": falha_uniao_total,
            "candidatas_examinadas": candidatas_examinadas,
            "candidatas_falharam": candidatas_falharam,
            "intersecoes_area": intersecoes_area,
            "contatos_lineares": contatos_lineares,
            "contatos_pontuais": contatos_pontuais,
            "falhas_por_etapa": falhas_por_etapa,
            "candidatas_invalidas": geometrias_invalidas,
            "falhas_geometricas": falhas_geometricas,
        }


class FerramentaSelecionarImovelAnalise(QgsMapToolIdentify):
    def __init__(self, canvas, camada_car, ao_selecionar, ao_erro):
        super().__init__(canvas)
        self.camada_car = camada_car
        self.ao_selecionar = ao_selecionar
        self.ao_erro = ao_erro

    def canvasReleaseEvent(self, evento):
        if evento.button() != Qt.LeftButton:
            return
        try:
            disponivel = (
                self.camada_car.isValid()
                and QgsProject.instance().mapLayer(
                    self.camada_car.id()
                )
                is not None
            )
        except (RuntimeError, TypeError):
            disponivel = False
        if not disponivel:
            self._reportar_erro(
                "A camada CAR não está mais disponível para seleção."
            )
            return
        try:
            resultados = self.identify(
                evento.x(),
                evento.y(),
                [self.camada_car],
                QgsMapToolIdentify.TopDownAll,
            )
            feicoes = [
                resultado.mFeature
                for resultado in resultados
                if resultado.mFeature is not None
            ]
        except (
            QgsCsException,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self._reportar_erro(
                "Falha ao selecionar o imóvel CAR: {}.".format(erro)
            )
            return
        if self.ao_selecionar is not None:
            self.ao_selecionar(feicoes)

    def _reportar_erro(self, mensagem):
        if self.ao_erro is not None:
            self.ao_erro(mensagem)

    def liberar(self):
        self.ao_selecionar = None
        self.ao_erro = None


class DestaqueParcelasAnalise:
    def __init__(self, canvas):
        self.destaque_car = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        self.destaque_car.setColor(QColor("#432307"))
        self.destaque_car.setFillColor(QColor(255, 210, 80, 90))
        self.destaque_car.setWidth(3)
        self.destaque_car.hide()
        self.destaque_sigef = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        self.destaque_sigef.setColor(QColor("#235D9F"))
        self.destaque_sigef.setFillColor(QColor(73, 125, 184, 70))
        self.destaque_sigef.setWidth(3)
        self.destaque_sigef.hide()
        self.destaque_intersecao = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        self.destaque_intersecao.setColor(QColor("#D32F2F"))
        self.destaque_intersecao.setFillColor(QColor(211, 47, 47, 110))
        self.destaque_intersecao.setWidth(2)
        self.destaque_intersecao.hide()
        self.destaque_contato_linear = QgsRubberBand(
            canvas,
            QgsWkbTypes.LineGeometry,
        )
        self.destaque_contato_linear.setColor(QColor("#D32F2F"))
        self.destaque_contato_linear.setWidth(4)
        self.destaque_contato_linear.hide()
        self.destaque_contato_pontual = QgsRubberBand(
            canvas,
            QgsWkbTypes.PointGeometry,
        )
        self.destaque_contato_pontual.setColor(QColor("#D32F2F"))
        self.destaque_contato_pontual.setWidth(5)
        self.destaque_contato_pontual.hide()

    def mostrar_imovel_car(self, camada_car, feicao):
        self.destaque_car.reset(QgsWkbTypes.PolygonGeometry)
        geometria = feicao.geometry()
        if geometria is None or geometria.isNull() or geometria.isEmpty():
            return
        self.destaque_car.setToGeometry(geometria, camada_car)
        self.destaque_car.show()

    def mostrar_resultado(
        self,
        geometria_car,
        camada_car,
        resultado,
        camada_sigef,
    ):
        self.limpar()
        self.destaque_car.setToGeometry(geometria_car, camada_car)
        self.destaque_car.show()
        self.destaque_sigef.setToGeometry(
            resultado["geometria_parcela"],
            camada_sigef,
        )
        self.destaque_sigef.show()

        geometria_intersecao = resultado["geometria_intersecao"]
        tipo_relacao = resultado["tipo_relacao"]
        if tipo_relacao == "Contato linear (sem área)":
            banda = self.destaque_contato_linear
        elif tipo_relacao == "Contato pontual (sem área)":
            banda = self.destaque_contato_pontual
        else:
            banda = self.destaque_intersecao
        banda.setToGeometry(geometria_intersecao, camada_sigef)
        banda.show()

    def limpar_parcelas(self):
        self.destaque_sigef.reset(QgsWkbTypes.PolygonGeometry)
        self.destaque_sigef.hide()
        self.destaque_intersecao.reset(QgsWkbTypes.PolygonGeometry)
        self.destaque_intersecao.hide()
        self.destaque_contato_linear.reset(QgsWkbTypes.LineGeometry)
        self.destaque_contato_linear.hide()
        self.destaque_contato_pontual.reset(QgsWkbTypes.PointGeometry)
        self.destaque_contato_pontual.hide()

    def limpar(self):
        self.destaque_car.reset(QgsWkbTypes.PolygonGeometry)
        self.destaque_car.hide()
        self.limpar_parcelas()

    def liberar(self):
        self.limpar()
        self.destaque_car.deleteLater()
        self.destaque_sigef.deleteLater()
        self.destaque_intersecao.deleteLater()
        self.destaque_contato_linear.deleteLater()
        self.destaque_contato_pontual.deleteLater()
