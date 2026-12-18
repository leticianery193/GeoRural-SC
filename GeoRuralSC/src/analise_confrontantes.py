import math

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
    QgsSpatialIndex,
    QgsVectorLayer,
    QgsWkbTypes,
)


_CRS_SIRGAS_2000 = QgsCoordinateReferenceSystem("EPSG:4674")
_CRS_WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
_CAMPOS_ID = {
    "CAR": "cod_imovel",
    "SIGEF": "parcela_codigo",
}
_CAMPOS_CADASTRAIS = {
    "CAR": (
        "cod_imovel",
        "cod_estado",
        "municipio",
        "nom_tema",
        "des_condic",
        "ind_status",
        "num_area",
        "mod_fiscal",
        "ind_tipo",
    ),
    "SIGEF": (
        "parcela_codigo",
        "status",
        "rt",
        "data_aprovacao",
        "data_submissao",
        "codigo_imovel",
        "situacao_informada",
        "municipio_id",
        "area_hectares",
        "registro_cns",
        "registro_matricula",
        "natureza",
        "data_registro",
        "transcricao",
        "nome_area",
        "tipo_envio",
        "uf_id",
    ),
}
_CAMPOS_CORRESPONDENCIA = ("cod_imovel", "codigo_imovel")


def _nome_fonte(fonte):
    nome = str(fonte).strip().upper()
    if nome not in _CAMPOS_ID:
        raise ValueError("A fonte deve ser 'CAR' ou 'SIGEF'.")
    return nome


def _atributo_nulo(valor):
    if valor is None:
        return True
    try:
        return bool(valor.isNull())
    except AttributeError:
        return False


def _criar_transformacao(crs_origem, crs_destino, contexto, descricao):
    if not crs_origem.isValid() or not crs_destino.isValid():
        raise ValueError(
            "SRC inválido ao preparar a transformação {}.".format(
                descricao
            )
        )
    try:
        return QgsCoordinateTransform(
            crs_origem,
            crs_destino,
            contexto,
        )
    except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
        raise ValueError(
            "Falha ao preparar transformação de coordenadas {}: {}."
            .format(descricao, erro)
        ) from erro


def _transformar_geometria(geometria, transformacao, descricao):
    if geometria is None or geometria.isNull() or geometria.isEmpty():
        raise ValueError(
            "Geometria nula ou vazia antes da transformação {}.".format(
                descricao
            )
        )
    copia = QgsGeometry(geometria)
    try:
        resultado = copia.transform(transformacao)
    except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
        raise ValueError(
            "Falha de transformação de coordenadas {}: {}.".format(
                descricao,
                erro,
            )
        ) from erro
    if resultado not in (
        Qgis.GeometryOperationResult.Success,
        Qgis.GeometryOperationResult.NothingHappened,
    ):
        raise ValueError(
            "A transformação de coordenadas {} retornou código {}."
            .format(descricao, resultado)
        )
    if copia.isNull() or copia.isEmpty():
        raise ValueError(
            "Geometria nula ou vazia após a transformação {}.".format(
                descricao
            )
        )
    return copia


def _crs_utm(geometria_4674, contexto):
    centroide = geometria_4674.centroid()
    if centroide.isNull() or centroide.isEmpty():
        raise ValueError(
            "Não foi possível determinar a localização da geometria "
            "de origem."
        )
    para_wgs84 = _criar_transformacao(
        _CRS_SIRGAS_2000,
        _CRS_WGS84,
        contexto,
        "do centroide para EPSG:4326",
    )
    centroide_wgs84 = _transformar_geometria(
        centroide,
        para_wgs84,
        "do centroide para EPSG:4326",
    )
    ponto = centroide_wgs84.asPoint()
    longitude = ponto.x()
    latitude = ponto.y()
    if not (-180 <= longitude <= 180 and -80 <= latitude <= 84):
        raise ValueError(
            "A origem está fora da área suportada por UTM."
        )
    zona = int((longitude + 180) // 6) + 1
    if latitude >= 0:
        if not 18 <= zona <= 22:
            raise ValueError("O fuso norte está fora da cobertura SIRGAS 2000 do Brasil.")
        codigo_epsg = 31954 + zona
    else:
        if not 17 <= zona <= 25:
            raise ValueError("O fuso sul está fora da cobertura SIRGAS 2000 do Brasil.")
        codigo_epsg = 31960 + zona
    crs = QgsCoordinateReferenceSystem("EPSG:{}".format(codigo_epsg))
    if (
        not crs.isValid()
        or crs.isGeographic()
        or crs.mapUnits() != Qgis.DistanceUnit.Meters
    ):
        raise ValueError(
            "O SRC UTM selecionado não é válido e métrico."
        )
    return crs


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
    return max(
        (
            _dimensao_maxima(parte)
            for parte in geometria.asGeometryCollection()
        ),
        default=-1,
    )


def _contorno_poligonal(geometria):
    tipo = QgsWkbTypes.geometryType(geometria.wkbType())
    if tipo != Qgis.GeometryType.Polygon:
        raise ValueError(
            "A geometria não é poligonal; não é possível determinar "
            "seu contorno cadastral."
        )
    if QgsWkbTypes.isMultiType(geometria.wkbType()):
        poligonos = geometria.asMultiPolygon()
    else:
        poligonos = [geometria.asPolygon()]
    linhas = []
    for poligono in poligonos:
        for anel in poligono:
            if len(anel) >= 2:
                linhas.append(QgsGeometry.fromPolylineXY(anel))
    if not linhas:
        raise ValueError(
            "A geometria poligonal não contém anéis de contorno."
        )
    return QgsGeometry.collectGeometry(linhas)


def _texto_identificador(valor):
    if _atributo_nulo(valor):
        return ""
    return str(valor).strip()


def _formatar_chaves_cadastrais(tipo, identificador, atributos):
    chaves = set()
    if tipo == "CAR":
        valor = identificador
        if "cod_imovel" in atributos:
            valor = atributos["cod_imovel"]
        texto = _texto_identificador(valor)
        if texto:
            chaves.add(texto)
    else:
        for campo in _CAMPOS_CORRESPONDENCIA:
            texto = _texto_identificador(atributos.get(campo))
            if texto:
                chaves.add(texto)
    return chaves


class AnalisadorConfrontantes:
    """Consulta possíveis confrontantes CAR/SIGEF em fontes vetoriais locais.

    Camadas de consulta são reabertas a partir da fonte, evitando alteração
    de subset, seleção ou estado das camadas presentes no projeto.
    """

    def __init__(self, camada_car, camada_sigef):
        self.camada_car = self._abrir_fonte(camada_car, "CAR")
        self.camada_sigef = self._abrir_fonte(camada_sigef, "SIGEF")
        self._indice_car = None
        self._quantidade_car_indexada = 0

    @staticmethod
    def _abrir_fonte(camada, tipo):
        if not isinstance(camada, QgsVectorLayer) or not camada.isValid():
            raise ValueError("A camada {} não está válida.".format(tipo))
        if not camada.crs().isValid():
            raise ValueError("O SRC da camada {} não está válido.".format(tipo))
        campos = camada.fields()
        campo_id = _CAMPOS_ID[tipo]
        if campos.indexFromName(campo_id) == -1:
            raise ValueError(
                "A camada {} não contém o campo identificador '{}'."
                .format(tipo, campo_id)
            )
        if camada.providerType().casefold() != "ogr":
            return camada
        try:
            consulta = QgsVectorLayer(
                camada.source(),
                "GeoCAR - consulta confrontantes {}".format(tipo),
                camada.providerType(),
            )
        except (RuntimeError, TypeError, ValueError) as erro:
            raise RuntimeError(
                "Não foi possível abrir uma fonte independente {}: {}."
                .format(tipo, erro)
            ) from erro
        if not consulta.isValid():
            raise RuntimeError(
                "Não foi possível abrir uma fonte independente {} válida."
                .format(tipo)
            )
        if not consulta.crs().isValid():
            raise ValueError(
                "O SRC da fonte independente {} não está válido.".format(
                    tipo
                )
            )
        if consulta.fields().indexFromName(campo_id) == -1:
            raise ValueError(
                "A fonte independente {} não contém o campo '{}'."
                .format(tipo, campo_id)
            )
        return consulta

    def _obter_ids_car_candidatos(
        self,
        extensao,
        ao_progredir=None,
    ):
        if self._indice_car is None:
            indice = QgsSpatialIndex()
            quantidade = 0
            if ao_progredir is not None:
                ao_progredir("indexando_car", 0, 0)
            for feicao in self.camada_car.getFeatures():
                geometria = feicao.geometry()
                if (
                    geometria is None
                    or geometria.isNull()
                    or geometria.isEmpty()
                ):
                    continue
                if not indice.addFeature(feicao):
                    raise RuntimeError(
                        "Não foi possível indexar o envelope da feição "
                        "CAR {}. A consulta foi interrompida para evitar "
                        "resultados incompletos.".format(feicao.id())
                    )
                quantidade += 1
                if (
                    ao_progredir is not None
                    and quantidade % 5000 == 0
                ):
                    ao_progredir("indexando_car", quantidade, 0)
            self._indice_car = indice
            self._quantidade_car_indexada = quantidade
            if ao_progredir is not None:
                ao_progredir(
                    "indice_car_concluido",
                    quantidade,
                    quantidade,
                )
            print(
                "GeoCAR - confrontantes | índice espacial CAR em memória "
                "construído para {} feições; será reutilizado nesta "
                "instância.".format(quantidade)
            )
        return self._indice_car.intersects(extensao)

    def analisar(
        self,
        geometria_origem,
        fonte_origem,
        identificador_origem,
        crs_origem,
        tolerancia_m=1.0,
        id_feicao_origem=None,
        atributos_origem=None,
        ao_progredir=None,
    ):
        """Retorna possíveis confrontantes e diagnósticos por candidata.

        ``atributos_origem`` é opcional. Para sinalizar possível
        correspondência CAR/SIGEF, forneça ``cod_imovel`` (CAR) ou
        ``codigo_imovel`` (SIGEF); relações cadastrais são comparadas por
        igualdade textual exata e nunca são tratadas como prova de identidade.
        """

        tipo_origem = _nome_fonte(fonte_origem)
        if not isinstance(crs_origem, QgsCoordinateReferenceSystem):
            raise ValueError("Informe o SRC QGIS da geometria de origem.")
        if not crs_origem.isValid():
            raise ValueError("O SRC da geometria de origem não está válido.")
        if (
            isinstance(tolerancia_m, bool)
            or not isinstance(tolerancia_m, (int, float))
            or not math.isfinite(tolerancia_m)
            or tolerancia_m < 0
        ):
            raise ValueError(
                "A tolerância deve ser um número finito não negativo "
                "em metros."
            )
        if (
            geometria_origem is None
            or geometria_origem.isNull()
            or geometria_origem.isEmpty()
        ):
            raise ValueError("A geometria de origem é nula ou vazia.")
        if not geometria_origem.isGeosValid():
            raise ValueError(
                "A geometria de origem é inválida; não foi corrigida "
                "automaticamente."
            )
        atributos_origem = dict(atributos_origem or {})
        contexto = QgsProject.instance().transformContext()
        para_4674 = _criar_transformacao(
            crs_origem,
            _CRS_SIRGAS_2000,
            contexto,
            "da origem para EPSG:4674",
        )
        origem_4674 = _transformar_geometria(
            geometria_origem,
            para_4674,
            "da origem para EPSG:4674",
        )
        if not origem_4674.isGeosValid():
            raise ValueError(
                "A geometria de origem ficou inválida após transformação "
                "para EPSG:4674."
            )
        crs_metrico = _crs_utm(origem_4674, contexto)
        para_metrico = _criar_transformacao(
            _CRS_SIRGAS_2000,
            crs_metrico,
            contexto,
            "de EPSG:4674 para {}".format(crs_metrico.authid()),
        )
        origem_metrica = _transformar_geometria(
            origem_4674,
            para_metrico,
            "da origem para {}".format(crs_metrico.authid()),
        )
        if not origem_metrica.isGeosValid():
            raise ValueError(
                "A geometria de origem ficou inválida após transformação "
                "para {}.".format(crs_metrico.authid())
            )
        try:
            contorno_origem = _contorno_poligonal(origem_metrica)
        except (RuntimeError, TypeError, ValueError) as erro:
            raise ValueError(
                "Falha ao extrair o contorno da geometria de origem: {}."
                .format(erro)
            ) from erro
        if contorno_origem.isNull() or contorno_origem.isEmpty():
            raise ValueError(
                "Não foi possível obter o contorno da geometria de origem."
            )
        area_origem_m2 = origem_metrica.area()

        extensao_metrica = QgsRectangle(origem_metrica.boundingBox())
        extensao_metrica.grow(float(tolerancia_m))
        fontes = (
            ("CAR", self.camada_car),
            ("SIGEF", self.camada_sigef),
        )
        resultados = []
        diagnosticos = []
        observacoes = []
        candidatas_examinadas = 0
        vistos = set()

        for tipo_candidato, camada in fontes:
            try:
                para_fonte = _criar_transformacao(
                    crs_metrico,
                    camada.crs(),
                    contexto,
                    "da extensão métrica para a fonte {}".format(
                        tipo_candidato
                    ),
                )
                extensao_fonte = para_fonte.transformBoundingBox(
                    extensao_metrica
                )
            except (
                QgsCsException,
                RuntimeError,
                TypeError,
                ValueError,
            ) as erro:
                diagnostico = {
                    "fonte": tipo_candidato,
                    "etapa": "transformação da extensão de busca",
                    "mensagem": str(erro),
                }
                diagnosticos.append(diagnostico)
                print(
                    "GeoCAR - confrontantes | fonte {} | etapa: {} | {}"
                    .format(
                        tipo_candidato,
                        diagnostico["etapa"],
                        erro,
                    )
                )
                continue

            campos_disponiveis = camada.fields()
            atributos_consulta = [
                campo
                for campo in _CAMPOS_CADASTRAIS[tipo_candidato]
                if campos_disponiveis.indexFromName(campo) != -1
            ]
            requisicao = QgsFeatureRequest()
            ids_car = None
            if tipo_candidato == "CAR":
                try:
                    ids_car = self._obter_ids_car_candidatos(
                        extensao_fonte,
                        ao_progredir=ao_progredir,
                    )
                except (RuntimeError, TypeError, ValueError) as erro:
                    diagnostico = {
                        "fonte": tipo_candidato,
                        "etapa": "construção/consulta do índice espacial",
                        "mensagem": str(erro),
                    }
                    diagnosticos.append(diagnostico)
                    print(
                        "GeoCAR - confrontantes | fonte CAR | etapa: {} "
                        "| {}".format(diagnostico["etapa"], erro)
                    )
                    continue
                requisicao.setFilterFids(ids_car)
                observacoes.append(
                    "Índice CAR em memória (construído uma vez por "
                    "instância): {} feições indexadas; {} candidatas "
                    "pelo envelope."
                    .format(self._quantidade_car_indexada, len(ids_car))
                )
            else:
                requisicao.setFilterRect(extensao_fonte)
                observacoes.append(
                    "SIGEF consultado por bounding box na fonte EPSG:4674 "
                    "com índice espacial RTree."
                )
            requisicao.setSubsetOfAttributes(
                atributos_consulta,
                campos_disponiveis,
            )
            para_4674_candidato = _criar_transformacao(
                camada.crs(),
                _CRS_SIRGAS_2000,
                contexto,
                "das geometrias {} para EPSG:4674".format(
                    tipo_candidato
                ),
            )
            origem_id = _texto_identificador(identificador_origem)
            try:
                total_candidatas = (
                    len(ids_car)
                    if tipo_candidato == "CAR"
                    else 0
                )
                if ao_progredir is not None:
                    ao_progredir(
                        "consultando_{}".format(tipo_candidato.casefold()),
                        0,
                        total_candidatas,
                    )
                examinadas_fonte = 0
                feicoes = (
                    ()
                    if tipo_candidato == "CAR" and not ids_car
                    else camada.getFeatures(requisicao)
                )
                for feicao in feicoes:
                    chave = (tipo_candidato, int(feicao.id()))
                    if chave in vistos:
                        continue
                    vistos.add(chave)
                    identificador = feicao.attribute(
                        _CAMPOS_ID[tipo_candidato]
                    )
                    if tipo_candidato == tipo_origem:
                        mesmo_id = (
                            id_feicao_origem is not None
                            and feicao.id() == id_feicao_origem
                        )
                        mesmo_identificador = (
                            origem_id
                            and _texto_identificador(identificador)
                            == origem_id
                        )
                        if mesmo_id or mesmo_identificador:
                            continue
                    candidatas_examinadas += 1
                    examinadas_fonte += 1
                    if (
                        ao_progredir is not None
                        and examinadas_fonte % 100 == 0
                    ):
                        ao_progredir(
                            "consultando_{}".format(
                                tipo_candidato.casefold()
                            ),
                            examinadas_fonte,
                            total_candidatas,
                        )
                    atributos = {
                        campo: feicao.attribute(campo)
                        for campo in atributos_consulta
                    }
                    resultado = self._analisar_candidata(
                        feicao,
                        tipo_candidato,
                        identificador,
                        atributos,
                        para_4674_candidato,
                        para_metrico,
                        origem_metrica,
                        contorno_origem,
                        tolerancia_m,
                    )
                    if resultado is None:
                        continue
                    resultados.append(resultado)
                    if resultado["tipo_relacao"] == "indeterminada":
                        diagnosticos.append(
                            {
                                "fonte": tipo_candidato,
                                "identificador": identificador,
                                "id_feicao": feicao.id(),
                                "etapa": resultado["etapa_falha"],
                                "mensagem": resultado["mensagem_falha"],
                            }
                        )
                if ao_progredir is not None:
                    ao_progredir(
                        "consulta_{}_concluida".format(
                            tipo_candidato.casefold()
                        ),
                        examinadas_fonte,
                        total_candidatas,
                    )
            except (
                QgsCsException,
                RuntimeError,
                TypeError,
                ValueError,
            ) as erro:
                diagnostico = {
                    "fonte": tipo_candidato,
                    "etapa": "consulta de candidatas",
                    "mensagem": str(erro),
                }
                diagnosticos.append(diagnostico)
                print(
                    "GeoCAR - confrontantes | fonte {} | etapa: {} | {}"
                    .format(
                        tipo_candidato,
                        diagnostico["etapa"],
                        erro,
                    )
                )

        self._marcar_correspondencias(
            resultados,
            tipo_origem,
            identificador_origem,
            atributos_origem,
        )
        resultados.sort(
            key=lambda item: (
                item["fonte"],
                str(item["identificador"] or "").casefold(),
                item["id_feicao"],
            )
        )
        return {
            "origem": {
                "fonte": tipo_origem,
                "identificador": identificador_origem,
                "id_feicao": id_feicao_origem,
            },
            "tolerancia_m": float(tolerancia_m),
            "crs_metrico": crs_metrico.authid(),
            "area_origem_m2": area_origem_m2,
            "candidatas_examinadas": candidatas_examinadas,
            "resultados": resultados,
            "diagnosticos": diagnosticos,
            "observacoes_desempenho": observacoes,
        }

    @staticmethod
    def _analisar_candidata(
        feicao,
        fonte,
        identificador,
        atributos,
        para_4674,
        para_metrico,
        origem_metrica,
        contorno_origem,
        tolerancia_m,
    ):
        def resultado_indeterminado(etapa, erro):
            mensagem = str(erro)
            diagnostico = (
                "GeoCAR - confrontantes | {} {!r} | feição {} | "
                "etapa: {} | {}"
            ).format(fonte, identificador, feicao.id(), etapa, mensagem)
            print(diagnostico)
            return {
                "fonte": fonte,
                "identificador": identificador,
                "id_feicao": feicao.id(),
                "tipo_relacao": "indeterminada",
                "distancia_m": None,
                "extensao_compartilhada_m": None,
                "area_sobreposicao_m2": None,
                "atributos": atributos,
                "etapa_falha": etapa,
                "mensagem_falha": mensagem,
                "possivel_correspondencia_cadastral": False,
                "aviso_correspondencia": (
                    "Relação espacial indeterminada; não permite "
                    "inferência cadastral."
                ),
            }

        try:
            geometria = feicao.geometry()
        except (RuntimeError, TypeError, ValueError) as erro:
            return resultado_indeterminado("leitura da geometria", erro)
        if geometria is None or geometria.isNull() or geometria.isEmpty():
            return resultado_indeterminado(
                "geometria nula ou vazia",
                "a feição candidata não contém geometria utilizável",
            )
        try:
            if not geometria.isGeosValid():
                return resultado_indeterminado(
                    "geometria inválida",
                    "a geometria original não foi corrigida",
                )
        except (RuntimeError, TypeError, ValueError) as erro:
            return resultado_indeterminado(
                "validação da geometria",
                erro,
            )
        try:
            geometria_4674 = _transformar_geometria(
                geometria,
                para_4674,
                "da candidata {} para EPSG:4674".format(fonte),
            )
            if not geometria_4674.isGeosValid():
                return resultado_indeterminado(
                    "validade após transformação para EPSG:4674",
                    "a geometria transformada ficou inválida",
                )
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            return resultado_indeterminado(
                "transformação de coordenadas para EPSG:4674",
                erro,
            )
        try:
            geometria_metrica = _transformar_geometria(
                geometria_4674,
                para_metrico,
                "da candidata para SRC métrico",
            )
            if not geometria_metrica.isGeosValid():
                return resultado_indeterminado(
                    "validade após transformação métrica",
                    "a geometria transformada ficou inválida",
                )
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            return resultado_indeterminado(
                "transformação de coordenadas para SRC métrico",
                erro,
            )

        try:
            intersecao = origem_metrica.intersection(geometria_metrica)
            if intersecao.isNull():
                return resultado_indeterminado(
                    "interseção das geometrias",
                    "a operação retornou geometria nula",
                )
            if not intersecao.isEmpty() and not intersecao.isGeosValid():
                return resultado_indeterminado(
                    "validade da geometria de interseção",
                    "a geometria resultante ficou inválida",
                )
            area_sobreposicao = (
                intersecao.area() if not intersecao.isEmpty() else 0.0
            )
            contorno_candidato = _contorno_poligonal(geometria_metrica)
            intersecao_contornos = contorno_origem.intersection(
                contorno_candidato
            )
            if intersecao_contornos.isNull():
                return resultado_indeterminado(
                    "interseção dos contornos",
                    "a operação retornou geometria nula",
                )
            if (
                not intersecao_contornos.isEmpty()
                and not intersecao_contornos.isGeosValid()
            ):
                return resultado_indeterminado(
                    "validade da interseção dos contornos",
                    "o resultado da interseção dos contornos é inválido",
                )
            extensao_compartilhada = (
                intersecao_contornos.length()
                if not intersecao_contornos.isEmpty()
                else 0.0
            )
            distancia = contorno_origem.distance(contorno_candidato)
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            return resultado_indeterminado(
                "operações geométricas de interseção ou distância",
                erro,
            )

        if area_sobreposicao > 0:
            tipo_relacao = "sobreposição de área"
        elif extensao_compartilhada > 0:
            tipo_relacao = "limite compartilhado"
            distancia = 0.0
        elif (
            not intersecao_contornos.isEmpty()
            and _dimensao_maxima(intersecao_contornos) == 0
        ):
            tipo_relacao = "contato pontual"
            distancia = 0.0
        elif distancia == 0:
            return resultado_indeterminado(
                "classificação da relação geométrica",
                "distância nula entre contornos sem geometria de contato "
                "válida",
            )
        elif distancia <= tolerancia_m:
            tipo_relacao = "proximidade sem contato"
        else:
            return None

        return {
            "fonte": fonte,
            "identificador": identificador,
            "id_feicao": feicao.id(),
            "tipo_relacao": tipo_relacao,
            "distancia_m": distancia,
            "extensao_compartilhada_m": extensao_compartilhada,
            "area_sobreposicao_m2": area_sobreposicao,
            "atributos": atributos,
            "etapa_falha": None,
            "mensagem_falha": None,
            "possivel_correspondencia_cadastral": False,
            "aviso_correspondencia": None,
        }

    @staticmethod
    def _marcar_correspondencias(
        resultados,
        tipo_origem,
        identificador_origem,
        atributos_origem,
    ):
        origem_chaves = _formatar_chaves_cadastrais(
            tipo_origem,
            identificador_origem,
            atributos_origem,
        )
        chaves_car = {}
        chaves_sigef = {}
        for resultado in resultados:
            if resultado["tipo_relacao"] == "indeterminada":
                continue
            fonte = resultado["fonte"]
            chave = _formatar_chaves_cadastrais(
                fonte,
                resultado["identificador"],
                resultado["atributos"],
            )
            resultado["_chaves_temporarias"] = chave
            mapa = chaves_car if fonte == "CAR" else chaves_sigef
            for valor in chave:
                mapa.setdefault(valor, []).append(resultado)

            if fonte != tipo_origem and origem_chaves.intersection(chave):
                resultado["possivel_correspondencia_cadastral"] = True

        for valor in set(chaves_car).intersection(chaves_sigef):
            for resultado in chaves_car[valor] + chaves_sigef[valor]:
                resultado["possivel_correspondencia_cadastral"] = True

        for resultado in resultados:
            resultado.pop("_chaves_temporarias", None)
            if resultado["possivel_correspondencia_cadastral"]:
                resultado["aviso_correspondencia"] = (
                    "Código cadastral idêntico em fontes CAR/SIGEF; "
                    "possível correspondência a verificar, não é prova "
                    "de que representem o mesmo imóvel."
                )
            else:
                resultado["aviso_correspondencia"] = (
                    "Não foi identificada correspondência por código "
                    "cadastral exato."
                )


def analisar_confrontantes(
    geometria_origem,
    fonte_origem,
    identificador_origem,
    crs_origem,
    camada_car,
    camada_sigef,
    tolerancia_m=1.0,
    id_feicao_origem=None,
    atributos_origem=None,
    ao_progredir=None,
):
    """Função pública de conveniência para executar a análise."""

    analisador = AnalisadorConfrontantes(camada_car, camada_sigef)
    return analisador.analisar(
        geometria_origem=geometria_origem,
        fonte_origem=fonte_origem,
        identificador_origem=identificador_origem,
        crs_origem=crs_origem,
        tolerancia_m=tolerancia_m,
        id_feicao_origem=id_feicao_origem,
        atributos_origem=atributos_origem,
        ao_progredir=ao_progredir,
    )
