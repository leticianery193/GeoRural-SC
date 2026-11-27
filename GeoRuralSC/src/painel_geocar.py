import csv
import importlib.util
import math
import os
import unicodedata
from datetime import date, datetime

from qgis.PyQt.QtCore import (
    QDate,
    QEventLoop,
    QThread,
    Qt,
    QUrl,
    pyqtSignal,
)
from qgis.PyQt.QtGui import QColor, QDesktopServices
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QCompleter,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsCoordinateTransform,
    QgsCsException,
    QgsFeatureRequest,
    QgsGeometry,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.gui import QgsMapToolIdentify, QgsRubberBand

try:
    from qgis.core import QgsVariantUtils
except ImportError:
    QgsVariantUtils = None


_OBJECT_NAME = "GeoCARSC_Painel"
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


_CAMINHO_CAR_ESTADUAL = _caminho_dado_padrao("SC_AREA_IMOVEL.gpkg")
_FONTE_CAR_ESTADUAL = (
    "{}|layername=AREA_IMOVEL".format(_CAMINHO_CAR_ESTADUAL)
)
_CAMINHO_SIGEF = _caminho_dado_padrao("SC_SIGEF_PARCELAS.gpkg")
_painel_geocar = None
_funcao_carregar_camada_car = None
_funcao_carregar_camada_sigef = None
_funcao_aplicar_simbologia_car = None
_funcao_aplicar_simbologia_sigef = None
_classe_identificar_car = None
_classe_identificar_sigef = None
_componentes_analise_espacial = None
_classe_analisador_confrontantes = None
_gerador_relatorio_confrontantes_pdf = None
_identificacoes_confrontantes_pdf = None


def configurar_caminhos_bases(caminho_car, caminho_sigef, caminho_municipios, camada_municipios):
    """Configura as fontes externas usadas pelo painel do plugin."""
    global _CAMINHO_CAR_ESTADUAL
    global _FONTE_CAR_ESTADUAL
    global _CAMINHO_SIGEF

    _CAMINHO_CAR_ESTADUAL = os.path.abspath(caminho_car) if caminho_car else ""
    _FONTE_CAR_ESTADUAL = (
        "{}|layername=AREA_IMOVEL".format(_CAMINHO_CAR_ESTADUAL)
        if _CAMINHO_CAR_ESTADUAL
        else ""
    )
    _CAMINHO_SIGEF = os.path.abspath(caminho_sigef) if caminho_sigef else ""
    try:
        from .carregar_municipios_ibge import configurar_fonte_municipios
    except ImportError:
        from carregar_municipios_ibge import configurar_fonte_municipios
    configurar_fonte_municipios(caminho_municipios, camada_municipios)


def _obter_gerador_relatorio_confrontantes_pdf():
    global _gerador_relatorio_confrontantes_pdf
    global _identificacoes_confrontantes_pdf

    if _gerador_relatorio_confrontantes_pdf is not None:
        return _gerador_relatorio_confrontantes_pdf
    try:
        from . import relatorio_confrontantes_pdf as modulo
    except ImportError:
        try:
            import relatorio_confrontantes_pdf as modulo
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "relatorio_confrontantes_pdf.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_relatorio_confrontantes_pdf",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/relatorio_confrontantes_pdf.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
    _gerador_relatorio_confrontantes_pdf = (
        modulo.gerar_relatorio_confrontantes_pdf
    )
    _identificacoes_confrontantes_pdf = (
        modulo.identificacoes_confrontantes
    )
    return _gerador_relatorio_confrontantes_pdf


def _obter_classe_analisador_confrontantes():
    global _classe_analisador_confrontantes

    if _classe_analisador_confrontantes is not None:
        return _classe_analisador_confrontantes
    try:
        from .analise_confrontantes import AnalisadorConfrontantes
    except ImportError:
        try:
            from analise_confrontantes import AnalisadorConfrontantes
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "analise_confrontantes.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_analise_confrontantes",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/analise_confrontantes.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            AnalisadorConfrontantes = modulo.AnalisadorConfrontantes
    _classe_analisador_confrontantes = AnalisadorConfrontantes
    return AnalisadorConfrontantes


def _obter_componentes_analise_espacial():
    global _componentes_analise_espacial

    if _componentes_analise_espacial is not None:
        return _componentes_analise_espacial

    try:
        from .analise_espacial_car_sigef import (
            AnalisadorEspacialCAR_SIGEF,
            DestaqueParcelasAnalise,
            FerramentaSelecionarImovelAnalise,
        )
    except ImportError:
        try:
            from analise_espacial_car_sigef import (
                AnalisadorEspacialCAR_SIGEF,
                DestaqueParcelasAnalise,
                FerramentaSelecionarImovelAnalise,
            )
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "analise_espacial_car_sigef.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_analise_espacial_car_sigef",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/analise_espacial_car_sigef.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            AnalisadorEspacialCAR_SIGEF = (
                modulo.AnalisadorEspacialCAR_SIGEF
            )
            DestaqueParcelasAnalise = modulo.DestaqueParcelasAnalise
            FerramentaSelecionarImovelAnalise = (
                modulo.FerramentaSelecionarImovelAnalise
            )

    _componentes_analise_espacial = (
        AnalisadorEspacialCAR_SIGEF,
        DestaqueParcelasAnalise,
        FerramentaSelecionarImovelAnalise,
    )
    return _componentes_analise_espacial


def _obter_municipios_estaduais():
    if not os.path.isfile(_CAMINHO_CAR_ESTADUAL):
        raise OSError(
            "O GeoPackage estadual não foi encontrado: {}".format(
                _CAMINHO_CAR_ESTADUAL
            )
        )

    camada = QgsVectorLayer(
        _FONTE_CAR_ESTADUAL,
        "AREA_IMOVEL_municipios",
        "ogr",
    )
    if not camada.isValid():
        raise RuntimeError(
            "Não foi possível abrir a camada AREA_IMOVEL do GeoPackage "
            "estadual."
        )

    indice_municipio = camada.fields().indexFromName("municipio")
    if indice_municipio == -1:
        raise ValueError(
            "A camada AREA_IMOVEL não contém o campo 'municipio'."
        )

    requisicao = QgsFeatureRequest()
    requisicao.setFlags(QgsFeatureRequest.NoGeometry)
    requisicao.setSubsetOfAttributes(
        ["municipio"],
        camada.fields(),
    )

    municipios = set()
    for feicao in camada.getFeatures(requisicao):
        valor = feicao.attribute("municipio")
        if (
            valor is None
            or (
                QgsVariantUtils is not None
                and QgsVariantUtils.isNull(valor)
            )
        ):
            continue
        municipio = str(valor).strip()
        if municipio:
            municipios.add(municipio)

    def chave_alfabetica(nome):
        sem_acentos = "".join(
            caractere
            for caractere in unicodedata.normalize("NFKD", nome)
            if not unicodedata.combining(caractere)
        )
        return sem_acentos.casefold(), nome.casefold()

    return sorted(municipios, key=chave_alfabetica)


def _limpar_ferramenta_destruida(estado):
    canvas = estado.get("canvas")
    ferramenta = estado.get("ferramenta")
    ferramenta_anterior = estado.get("ferramenta_anterior")
    estado.clear()
    if canvas is None or ferramenta is None:
        return
    ferramenta.liberar()
    try:
        if canvas.mapTool() is ferramenta:
            if ferramenta_anterior is not None:
                canvas.setMapTool(ferramenta_anterior)
            else:
                canvas.unsetMapTool(ferramenta)
    except (RuntimeError, TypeError):
        try:
            canvas.unsetMapTool(ferramenta)
        except (RuntimeError, TypeError):
            pass
    ferramenta.deleteLater()


def _limpar_destaque_analise_destruido(estado):
    destaque = estado.pop("destaque", None)
    if destaque is not None:
        destaque.liberar()


def _limpar_confrontantes_destruidos(estado):
    canvas = estado.get("canvas")
    ferramenta = estado.get("ferramenta")
    anterior = estado.get("ferramenta_anterior")
    bandas = estado.get("bandas", ())
    estado.clear()
    if ferramenta is not None:
        ferramenta.liberar()
        try:
            if canvas is not None and canvas.mapTool() is ferramenta:
                if anterior is not None:
                    canvas.setMapTool(anterior)
                else:
                    canvas.unsetMapTool(ferramenta)
        except (RuntimeError, TypeError):
            pass
        ferramenta.deleteLater()
    for banda in bandas:
        try:
            banda.reset(QgsWkbTypes.PolygonGeometry)
            banda.deleteLater()
        except RuntimeError:
            continue


def _obter_funcao_carregamento():
    global _funcao_carregar_camada_car

    if _funcao_carregar_camada_car is not None:
        return _funcao_carregar_camada_car

    try:
        from .carregar_car import carregar_camada_car
    except ImportError:
        try:
            from carregar_car import carregar_camada_car
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_carregador = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "carregar_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_carregar_car",
                arquivo_carregador,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/carregar_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            carregar_camada_car = modulo.carregar_camada_car

    _funcao_carregar_camada_car = carregar_camada_car
    return carregar_camada_car


def _obter_funcao_carregamento_sigef():
    global _funcao_carregar_camada_sigef

    if _funcao_carregar_camada_sigef is not None:
        return _funcao_carregar_camada_sigef

    try:
        from .carregar_sigef import carregar_camada_sigef
    except ImportError:
        try:
            from carregar_sigef import carregar_camada_sigef
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_carregador = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "carregar_sigef.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_carregar_sigef",
                arquivo_carregador,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/carregar_sigef.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            carregar_camada_sigef = modulo.carregar_camada_sigef

    _funcao_carregar_camada_sigef = carregar_camada_sigef
    return carregar_camada_sigef


def _obter_funcoes_filtro_sigef():
    try:
        from .filtrar_sigef import (
            aplicar_filtro_municipal,
            limpar_filtro_municipal,
            listar_codigos_municipio,
            obter_resumo_filtrado,
            obter_subset_base,
            validar_correspondencia_codigos,
        )
    except ImportError:
        try:
            from filtrar_sigef import (
                aplicar_filtro_municipal,
                limpar_filtro_municipal,
                listar_codigos_municipio,
                obter_resumo_filtrado,
                obter_subset_base,
                validar_correspondencia_codigos,
            )
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            pasta_src = os.path.dirname(os.path.abspath(arquivo_painel))
            caminho_modulo = os.path.join(pasta_src, "filtrar_sigef.py")
            especificacao = importlib.util.spec_from_file_location(
                "geocar_filtrar_sigef",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/filtrar_sigef.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            aplicar_filtro_municipal = modulo.aplicar_filtro_municipal
            limpar_filtro_municipal = modulo.limpar_filtro_municipal
            listar_codigos_municipio = modulo.listar_codigos_municipio
            obter_resumo_filtrado = modulo.obter_resumo_filtrado
            obter_subset_base = modulo.obter_subset_base
            validar_correspondencia_codigos = (
                modulo.validar_correspondencia_codigos
            )
    return (
        aplicar_filtro_municipal,
        limpar_filtro_municipal,
        listar_codigos_municipio,
        obter_resumo_filtrado,
        obter_subset_base,
        validar_correspondencia_codigos,
    )


def _obter_funcoes_municipios_ibge():
    try:
        from .carregar_municipios_ibge import (
            carregar_camada_municipios_ibge,
            codigo_limite_auxiliar,
            exibir_limite_municipal,
            garantir_limite_acima_sigef,
            listar_municipios_ibge,
            obter_camada_auxiliar,
            remover_limite_auxiliar,
            visibilidade_auxiliar_anterior,
        )
    except ImportError:
        try:
            from carregar_municipios_ibge import (
                carregar_camada_municipios_ibge,
                codigo_limite_auxiliar,
                exibir_limite_municipal,
                garantir_limite_acima_sigef,
                listar_municipios_ibge,
                obter_camada_auxiliar,
                remover_limite_auxiliar,
                visibilidade_auxiliar_anterior,
            )
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "carregar_municipios_ibge.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_carregar_municipios_ibge",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/carregar_municipios_ibge.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            carregar_camada_municipios_ibge = (
                modulo.carregar_camada_municipios_ibge
            )
            codigo_limite_auxiliar = modulo.codigo_limite_auxiliar
            exibir_limite_municipal = modulo.exibir_limite_municipal
            garantir_limite_acima_sigef = (
                modulo.garantir_limite_acima_sigef
            )
            listar_municipios_ibge = modulo.listar_municipios_ibge
            obter_camada_auxiliar = modulo.obter_camada_auxiliar
            remover_limite_auxiliar = modulo.remover_limite_auxiliar
            visibilidade_auxiliar_anterior = (
                modulo.visibilidade_auxiliar_anterior
            )
    return (
        carregar_camada_municipios_ibge,
        listar_municipios_ibge,
        exibir_limite_municipal,
        garantir_limite_acima_sigef,
        remover_limite_auxiliar,
        obter_camada_auxiliar,
        codigo_limite_auxiliar,
        visibilidade_auxiliar_anterior,
    )


def _obter_classe_identificacao_sigef():
    global _classe_identificar_sigef

    if _classe_identificar_sigef is not None:
        return _classe_identificar_sigef

    try:
        from .identificar_sigef import IdentificarSIGEF
    except ImportError:
        try:
            from identificar_sigef import IdentificarSIGEF
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "identificar_sigef.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_identificar_sigef",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/identificar_sigef.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            IdentificarSIGEF = modulo.IdentificarSIGEF
    _classe_identificar_sigef = IdentificarSIGEF
    return IdentificarSIGEF


def _obter_funcao_leitura_manifesto():
    try:
        from .metadados_car import ler_manifesto
    except ImportError:
        try:
            from metadados_car import ler_manifesto
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_metadados = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "metadados_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_metadados_car",
                arquivo_metadados,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/metadados_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            ler_manifesto = modulo.ler_manifesto

    return ler_manifesto


def _obter_funcao_verificar_atualizacao():
    try:
        from .verificar_atualizacao_car import verificar_atualizacao
    except ImportError:
        try:
            from verificar_atualizacao_car import verificar_atualizacao
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_verificacao = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "verificar_atualizacao_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_verificar_atualizacao_car",
                arquivo_verificacao,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/verificar_atualizacao_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            verificar_atualizacao = modulo.verificar_atualizacao

    return verificar_atualizacao


def _obter_funcao_verificar_integridade():
    try:
        from .verificar_integridade_car import verificar_integridade
    except ImportError:
        try:
            from verificar_integridade_car import verificar_integridade
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_integridade = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "verificar_integridade_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_verificar_integridade_car",
                arquivo_integridade,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/verificar_integridade_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            verificar_integridade = modulo.verificar_integridade

    return verificar_integridade


def _obter_funcao_simbologia():
    global _funcao_aplicar_simbologia_car

    if _funcao_aplicar_simbologia_car is not None:
        return _funcao_aplicar_simbologia_car

    try:
        from .simbologia_car import aplicar_simbologia_car
    except ImportError:
        try:
            from simbologia_car import aplicar_simbologia_car
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_simbologia = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "simbologia_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_simbologia_car",
                arquivo_simbologia,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/simbologia_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            aplicar_simbologia_car = modulo.aplicar_simbologia_car

    _funcao_aplicar_simbologia_car = aplicar_simbologia_car
    return aplicar_simbologia_car


def _obter_funcao_simbologia_sigef():
    global _funcao_aplicar_simbologia_sigef

    if _funcao_aplicar_simbologia_sigef is not None:
        return _funcao_aplicar_simbologia_sigef

    try:
        from .simbologia_sigef import aplicar_simbologia_sigef
    except ImportError:
        try:
            from simbologia_sigef import aplicar_simbologia_sigef
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "simbologia_sigef.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_simbologia_sigef",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar "
                    "src/simbologia_sigef.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            aplicar_simbologia_sigef = modulo.aplicar_simbologia_sigef

    _funcao_aplicar_simbologia_sigef = aplicar_simbologia_sigef
    return aplicar_simbologia_sigef


def _obter_classe_identificacao():
    global _classe_identificar_car

    if _classe_identificar_car is not None:
        return _classe_identificar_car

    try:
        from .identificar_car import IdentificarCAR
    except ImportError:
        try:
            from identificar_car import IdentificarCAR
        except ImportError:
            arquivo_painel = globals().get(
                "__file__",
                __file__,
            )
            arquivo_identificacao = os.path.join(
                os.path.dirname(os.path.abspath(arquivo_painel)),
                "identificar_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_identificar_car",
                arquivo_identificacao,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/identificar_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            IdentificarCAR = modulo.IdentificarCAR

    _classe_identificar_car = IdentificarCAR
    return IdentificarCAR


class _ThreadVerificacaoAtualizacao(QThread):
    resultado_pronto = pyqtSignal(object)

    def run(self):
        try:
            if self.isInterruptionRequested():
                self.resultado_pronto.emit(
                    {
                        "estado": "erro",
                        "data_consultada": None,
                        "data_hora_consultada_utc": None,
                        "data_registrada": None,
                        "mensagem": "Consulta cancelada antes de iniciar.",
                    }
                )
                return
            verificar_atualizacao = _obter_funcao_verificar_atualizacao()
            resultado = verificar_atualizacao()
        except Exception as erro:
            resultado = {
                "estado": "erro",
                "data_consultada": None,
                "data_hora_consultada_utc": None,
                "data_registrada": None,
                "mensagem": (
                    "Falha inesperada ao consultar o SICAR: {}".format(
                        erro
                    )
                ),
            }
        self.resultado_pronto.emit(resultado)


class _ThreadVerificacaoIntegridade(QThread):
    resultado_pronto = pyqtSignal(object)

    def run(self):
        try:
            if self.isInterruptionRequested():
                self.resultado_pronto.emit(
                    {
                        "estado": "erro",
                        "mensagem": "Verificação cancelada antes de iniciar.",
                    }
                )
                return
            verificar_integridade = _obter_funcao_verificar_integridade()
            resultado = verificar_integridade()
        except Exception as erro:
            resultado = {
                "estado": "erro",
                "caminho_arquivo": None,
                "tamanho_registrado_bytes": None,
                "tamanho_calculado_bytes": None,
                "sha256_registrado": None,
                "sha256_calculado": None,
                "mensagem": (
                    "Falha inesperada ao verificar a integridade: "
                    "{}".format(erro)
                ),
            }
        self.resultado_pronto.emit(resultado)


class _FerramentaSelecionarOrigemConfrontantes(QgsMapToolIdentify):
    def __init__(self, canvas, camada, ao_selecionar, ao_erro):
        super().__init__(canvas)
        self.camada = camada
        self.ao_selecionar = ao_selecionar
        self.ao_erro = ao_erro

    def canvasReleaseEvent(self, evento):
        if evento.button() != Qt.LeftButton:
            return
        try:
            if (
                not self.camada.isValid()
                or QgsProject.instance().mapLayer(self.camada.id()) is None
            ):
                raise RuntimeError(
                    "A camada de origem deixou de estar disponível."
                )
            resultados = self.identify(
                evento.x(),
                evento.y(),
                [self.camada],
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
            if self.ao_erro is not None:
                self.ao_erro(str(erro))
            return
        if self.ao_selecionar is not None:
            self.ao_selecionar(feicoes)

    def liberar(self):
        self.ao_selecionar = None
        self.ao_erro = None
        self.camada = None


class GeoCARPainel(QDockWidget):
    def __init__(self, parent=None):
        super().__init__(
            "GeoRuralSC — Inteligência Territorial Rural",
            parent,
        )
        self.setObjectName(_OBJECT_NAME)
        self.setAllowedAreas(
            Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea
        )
        self.setMinimumWidth(300)
        self.iface = None
        self.camada_car = None
        self._thread_verificacao_atualizacao = None
        self._thread_verificacao_integridade = None
        self.ferramenta_identificacao = None
        self.ferramenta_anterior = None
        self._desativando_consulta = False
        self._alterando_botao_consulta = False
        self._codigo_car_copiavel = ""
        self._estado_ferramenta = {}
        self.camada_sigef = None
        self._subset_sigef_original = ""
        self.camada_municipios_ibge = None
        self._municipios_ibge = []
        self._camada_limite_sigef = None
        self.ferramenta_identificacao_sigef = None
        self.ferramenta_anterior_sigef = None
        self._estado_ferramenta_sigef = {}
        self._alterando_botao_consulta_sigef = False
        self._desativando_consulta_sigef = False
        self._visibilidade_sigef_antes = None
        self._visibilidade_limite_sigef_antes = None
        self._visibilidade_car_temporaria = {}
        self._restaurando_visibilidade_sigef = False
        self._municipios_analise = []
        self._analisador_espacial = None
        self._feicao_car_analise = None
        self._codigo_municipio_analise = None
        self._resultados_intersecoes = []
        self._resultado_analise_exportacao = None
        self._contexto_analise_exportacao = None
        self._ferramenta_selecao_analise = None
        self._ferramenta_anterior_analise = None
        self._estado_ferramenta_analise = {}
        self._destaque_parcelas_analise = None
        self._estado_destaque_analise = {}
        self._analisador_confrontantes = None
        self._origem_confrontantes = None
        self._resultados_confrontantes = []
        self._identificacoes_resultados_confrontantes = {}
        self._resultado_confrontantes_exportacao = None
        self._contexto_confrontantes_exportacao = None
        self._ferramenta_confrontantes = None
        self._ferramenta_anterior_confrontantes = None
        self._destaques_confrontantes = {}
        self._estado_confrontantes = {}
        self._analisando_confrontantes = False
        self.destroyed.connect(
            lambda _objeto=None, estado=self._estado_ferramenta:
            _limpar_ferramenta_destruida(estado)
        )
        self.destroyed.connect(
            lambda _objeto=None, estado=self._estado_ferramenta_sigef:
            _limpar_ferramenta_destruida(estado)
        )
        self.destroyed.connect(
            lambda _objeto=None, estado=self._estado_ferramenta_analise:
            _limpar_ferramenta_destruida(estado)
        )
        self.destroyed.connect(
            lambda _objeto=None, estado=self._estado_destaque_analise:
            _limpar_destaque_analise_destruido(estado)
        )
        self.destroyed.connect(
            lambda _objeto=None, estado=self._estado_confrontantes:
            _limpar_confrontantes_destruidos(estado)
        )

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        conteudo = QWidget()
        layout = QVBoxLayout(conteudo)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        layout.addWidget(self._criar_cabecalho())

        self.abas = QTabWidget()
        aba_car = QWidget()
        layout_car = QVBoxLayout(aba_car)
        layout_car.setContentsMargins(0, 0, 0, 0)
        layout_car.setSpacing(14)
        layout_car.addWidget(self._criar_secao_municipio())
        layout_car.addWidget(self._criar_secao_arquivo())
        layout_car.addWidget(self._criar_secao_resumo())
        layout_car.addWidget(self._criar_secao_ficha())
        layout_car.addWidget(self._criar_secao_legenda())

        informativo = QLabel(
            "O Cadastro Ambiental Rural (CAR) é um registro eletrônico "
            "obrigatório para imóveis rurais. A inscrição não comprova, "
            "por si só, a regularidade ambiental ou a propriedade do imóvel."
        )
        informativo.setWordWrap(True)
        layout_car.addWidget(informativo)

        layout_car.addWidget(self._criar_rodape())

        self.abas.addTab(aba_car, "CAR")
        self.abas.addTab(self._criar_aba_sigef(), "SIGEF")
        self.abas.addTab(self._criar_aba_analise(), "Análise")
        self.abas.addTab(
            self._criar_aba_confrontantes(),
            "Confrontantes",
        )
        self.abas.addTab(self._criar_aba_dados(), "Dados")
        self.abas.setCurrentIndex(0)
        self.abas.currentChanged.connect(self._ao_alterar_aba)
        self.seletor_municipio.currentTextChanged.connect(
            self._ao_mudar_municipio_confrontantes
        )
        self.seletor_municipio_sigef.currentIndexChanged.connect(
            self._ao_mudar_municipio_confrontantes
        )
        layout.addWidget(self.abas)

        scroll_area.setWidget(conteudo)
        self.setWidget(scroll_area)

    @staticmethod
    def _criar_cabecalho():
        cabecalho = QFrame()
        cabecalho.setObjectName("cabecalhoGeoCAR")
        cabecalho.setAttribute(Qt.WA_StyledBackground, True)
        cabecalho.setStyleSheet("background-color: #432307;")
        layout = QHBoxLayout(cabecalho)
        layout.setContentsMargins(12, 8, 12, 8)
        titulo = QLabel(
            "GeoRuralSC — Inteligência Territorial Rural",
            cabecalho,
        )
        titulo.setObjectName("tituloGeoCAR")
        titulo.setWordWrap(True)
        titulo.setStyleSheet(
            "color: #FFFDD6; font-size: 12px; font-weight: bold;"
        )
        layout.addWidget(titulo)
        layout.addStretch(1)
        return cabecalho

    def _criar_aba_sigef(self):
        aba = QWidget()
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        titulo = QLabel("Parcelas SIGEF — INCRA")
        titulo.setObjectName("tituloSecaoGeoCAR")
        layout.addWidget(titulo)

        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(6)
        informacoes = (
            ("Fonte:", "INCRA — SIGEF"),
            ("Arquivo local:", os.path.basename(_CAMINHO_SIGEF)),
            ("Camada interna:", "SIGEF_PARCELAS_SC"),
            ("SRC:", "EPSG:4674 — SIRGAS 2000"),
        )
        for linha, (rotulo, valor) in enumerate(informacoes):
            grade.addWidget(QLabel(rotulo), linha, 0)
            texto = QLabel(valor)
            texto.setWordWrap(True)
            texto.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grade.addWidget(texto, linha, 1)
        layout.addLayout(grade)

        aviso_codigos = QLabel(
            "Selecione pelo nome oficial IBGE. O código CD_MUN é "
            "relacionado a municipio_id somente após validação exata."
        )
        aviso_codigos.setWordWrap(True)
        aviso_codigos.setStyleSheet("color: #666666; font-size: 9px;")
        layout.addWidget(aviso_codigos)

        self.seletor_municipio_sigef = QComboBox()
        self.seletor_municipio_sigef.setEditable(True)
        self.seletor_municipio_sigef.setInsertPolicy(QComboBox.NoInsert)
        self.seletor_municipio_sigef.addItem(
            "Carregue as parcelas para listar municípios",
            None,
        )
        completador = QCompleter(self.seletor_municipio_sigef)
        completador.setCaseSensitivity(Qt.CaseInsensitive)
        completador.setFilterMode(Qt.MatchContains)
        self.seletor_municipio_sigef.setCompleter(completador)
        self.seletor_municipio_sigef.setEnabled(False)
        self.seletor_municipio_sigef.setToolTip(
            "Municípios oficiais IBGE de Santa Catarina."
        )
        layout.addWidget(self.seletor_municipio_sigef)

        linha_filtro = QHBoxLayout()
        self.botao_aplicar_filtro_sigef = QPushButton(
            "Aplicar filtro"
        )
        self.botao_aplicar_filtro_sigef.setEnabled(False)
        self.botao_aplicar_filtro_sigef.clicked.connect(
            self._aplicar_filtro_sigef
        )
        self.botao_limpar_filtro_sigef = QPushButton(
            "Limpar filtro"
        )
        self.botao_limpar_filtro_sigef.setEnabled(False)
        self.botao_limpar_filtro_sigef.clicked.connect(
            self._limpar_filtro_sigef
        )
        linha_filtro.addWidget(self.botao_aplicar_filtro_sigef)
        linha_filtro.addWidget(self.botao_limpar_filtro_sigef)
        layout.addLayout(linha_filtro)

        self.botao_carregar_sigef = QPushButton(
            "Carregar parcelas SIGEF"
        )
        self.botao_carregar_sigef.clicked.connect(
            self._carregar_parcelas_sigef
        )
        layout.addWidget(self.botao_carregar_sigef)

        self.status_sigef = QLabel(
            "A camada não foi carregada."
        )
        self.status_sigef.setWordWrap(True)
        self.status_sigef.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.status_sigef)

        self.botao_consultar_sigef = QPushButton(
            "Identificar parcela no mapa"
        )
        self.botao_consultar_sigef.setCheckable(True)
        self.botao_consultar_sigef.setEnabled(False)
        self.botao_consultar_sigef.toggled.connect(
            self._alternar_consulta_sigef
        )
        layout.addWidget(self.botao_consultar_sigef)

        self.mensagem_ficha_sigef = QLabel(
            "Ative a identificação e clique em uma parcela SIGEF."
        )
        self.mensagem_ficha_sigef.setWordWrap(True)
        layout.addWidget(self.mensagem_ficha_sigef)

        ficha = QGridLayout()
        ficha.setHorizontalSpacing(10)
        ficha.setVerticalSpacing(4)
        self.valores_ficha_sigef = {}
        campos_ficha = (
            ("Código da parcela", "parcela_codigo"),
            ("Status", "status"),
            ("Área (ha)", "area_hectares"),
            ("Código municipal", "municipio_id"),
            ("CNS", "registro_cns"),
            ("Matrícula", "registro_matricula"),
            ("Natureza", "natureza"),
            ("Código do imóvel", "codigo_imovel"),
            ("Código da UF", "uf_id"),
        )
        for linha, (rotulo, campo) in enumerate(campos_ficha):
            ficha.addWidget(QLabel(rotulo + ":"), linha, 0)
            valor = QLabel("Não informado")
            valor.setWordWrap(True)
            valor.setTextInteractionFlags(Qt.TextSelectableByMouse)
            ficha.addWidget(valor, linha, 1)
            self.valores_ficha_sigef[campo] = valor
        layout.addLayout(ficha)
        layout.addStretch(1)
        return aba

    def _criar_aba_analise(self):
        aba = QWidget()
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        titulo = QLabel("Consulta espacial CAR × SIGEF")
        titulo.setObjectName("tituloSecaoGeoCAR")
        layout.addWidget(titulo)

        orientacao = QLabel(
            "Escolha o município IBGE, mantenha o filtro municipal CAR "
            "correspondente, selecione um imóvel no mapa e solicite a "
            "consulta. Interseções não representam avaliação jurídica "
            "ou irregularidade."
        )
        orientacao.setWordWrap(True)
        orientacao.setStyleSheet("color: #666666; font-size: 9px;")
        layout.addWidget(orientacao)

        self.seletor_municipio_analise = QComboBox()
        self.seletor_municipio_analise.setEditable(True)
        self.seletor_municipio_analise.setInsertPolicy(QComboBox.NoInsert)
        self.seletor_municipio_analise.addItem(
            "Abra a aba para carregar municípios IBGE",
            None,
        )
        completador = QCompleter(self.seletor_municipio_analise)
        completador.setCaseSensitivity(Qt.CaseInsensitive)
        completador.setFilterMode(Qt.MatchContains)
        self.seletor_municipio_analise.setCompleter(completador)
        self.seletor_municipio_analise.setEnabled(False)
        self.seletor_municipio_analise.currentIndexChanged.connect(
            self._ao_mudar_municipio_analise
        )
        layout.addWidget(self.seletor_municipio_analise)

        self.botao_carregar_sigef_analise = QPushButton(
            "Carregar parcelas SIGEF"
        )
        self.botao_carregar_sigef_analise.clicked.connect(
            self._carregar_parcelas_sigef
        )
        layout.addWidget(self.botao_carregar_sigef_analise)

        self.botao_selecionar_car_analise = QPushButton(
            "Selecionar imóvel CAR no mapa"
        )
        self.botao_selecionar_car_analise.setCheckable(True)
        self.botao_selecionar_car_analise.setEnabled(False)
        self.botao_selecionar_car_analise.toggled.connect(
            self._alternar_selecao_car_analise
        )
        layout.addWidget(self.botao_selecionar_car_analise)

        self.botao_consultar_intersecoes = QPushButton(
            "Consultar interseções"
        )
        self.botao_consultar_intersecoes.setEnabled(False)
        self.botao_consultar_intersecoes.clicked.connect(
            self._consultar_intersecoes
        )
        layout.addWidget(self.botao_consultar_intersecoes)

        self.botao_exportar_analise_csv = QPushButton(
            "Exportar resultados (CSV)"
        )
        self.botao_exportar_analise_csv.setEnabled(False)
        self.botao_exportar_analise_csv.clicked.connect(
            self._exportar_resultados_analise_csv
        )
        layout.addWidget(self.botao_exportar_analise_csv)

        self.status_analise = QLabel(
            "Nenhuma consulta espacial foi executada."
        )
        self.status_analise.setWordWrap(True)
        self.status_analise.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.status_analise)

        self.resumo_diagnostico_analise = QLabel(
            "Diagnóstico: nenhuma consulta foi executada."
        )
        self.resumo_diagnostico_analise.setWordWrap(True)
        self.resumo_diagnostico_analise.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.resumo_diagnostico_analise)

        self.identificador_car_analise = QLabel(
            "Imóvel CAR: não selecionado"
        )
        self.identificador_car_analise.setWordWrap(True)
        self.identificador_car_analise.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.identificador_car_analise)

        self.resumo_cobertura_analise = QLabel(
            "Cobertura total: ainda não calculada."
        )
        self.resumo_cobertura_analise.setWordWrap(True)
        layout.addWidget(self.resumo_cobertura_analise)

        self.tabela_intersecoes = QTableWidget(0, 6)
        self.tabela_intersecoes.setHorizontalHeaderLabels(
            (
                "Código SIGEF",
                "Status",
                "Tipo de relação",
                "Área (m²)",
                "Área (ha)",
                "% da área CAR",
            )
        )
        self.tabela_intersecoes.setEditTriggers(
            QTableWidget.NoEditTriggers
        )
        self.tabela_intersecoes.setSelectionBehavior(
            QTableWidget.SelectRows
        )
        self.tabela_intersecoes.setWordWrap(True)
        self.tabela_intersecoes.setMinimumHeight(130)
        self.tabela_intersecoes.horizontalHeader().setStretchLastSection(
            True
        )
        self.tabela_intersecoes.currentCellChanged.connect(
            self._ao_selecionar_linha_intersecao
        )
        layout.addWidget(self.tabela_intersecoes)
        layout.addStretch(1)
        return aba

    def _criar_aba_confrontantes(self):
        aba = QWidget()
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        titulo = QLabel("Possíveis confrontantes CAR × SIGEF")
        titulo.setObjectName("tituloSecaoGeoCAR")
        layout.addWidget(titulo)

        orientacao = QLabel(
            "A consulta apresenta relações espaciais possíveis; "
            "proximidade não comprova confrontação e resultados não "
            "representam conclusão jurídica."
        )
        orientacao.setWordWrap(True)
        orientacao.setStyleSheet("font-size: 9px;")
        layout.addWidget(orientacao)

        linha_fonte = QHBoxLayout()
        linha_fonte.addWidget(QLabel("Origem:"))
        self.seletor_fonte_confrontantes = QComboBox()
        self.seletor_fonte_confrontantes.addItem(
            "Imóvel CAR",
            "CAR",
        )
        self.seletor_fonte_confrontantes.addItem(
            "Parcela SIGEF",
            "SIGEF",
        )
        self.seletor_fonte_confrontantes.currentIndexChanged.connect(
            self._ao_mudar_fonte_confrontantes
        )
        linha_fonte.addWidget(self.seletor_fonte_confrontantes, 1)
        layout.addLayout(linha_fonte)

        self.botao_selecionar_origem_confrontantes = QPushButton(
            "Selecionar origem no mapa"
        )
        self.botao_selecionar_origem_confrontantes.setEnabled(False)
        self.botao_selecionar_origem_confrontantes.setCheckable(True)
        self.botao_selecionar_origem_confrontantes.toggled.connect(
            self._alternar_selecao_confrontantes
        )
        layout.addWidget(self.botao_selecionar_origem_confrontantes)

        self.botao_carregar_camadas_confrontantes = QPushButton(
            "Carregar camadas necessárias"
        )
        self.botao_carregar_camadas_confrontantes.clicked.connect(
            self._carregar_camadas_confrontantes
        )
        layout.addWidget(self.botao_carregar_camadas_confrontantes)

        self.identificador_origem_confrontantes = QLabel(
            "Origem selecionada: nenhuma"
        )
        self.identificador_origem_confrontantes.setStyleSheet(
            "font-weight: bold;"
        )
        self.identificador_origem_confrontantes.setWordWrap(True)
        self.identificador_origem_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.identificador_origem_confrontantes)

        self.identificador_candidata_confrontantes = QLabel(
            "Resultado selecionado: nenhum"
        )
        self.identificador_candidata_confrontantes.setStyleSheet(
            "font-weight: bold;"
        )
        self.identificador_candidata_confrontantes.setWordWrap(True)
        self.identificador_candidata_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.identificador_candidata_confrontantes)

        self.botao_detalhes_confrontante = QPushButton(
            "Mostrar identificação e dados cadastrais"
        )
        self.botao_detalhes_confrontante.setCheckable(True)
        self.botao_detalhes_confrontante.toggled.connect(
            self._alternar_detalhes_confrontante
        )
        layout.addWidget(self.botao_detalhes_confrontante)
        self.painel_detalhes_confrontante = QFrame()
        self.painel_detalhes_confrontante.setFrameShape(QFrame.StyledPanel)
        layout_detalhes = QVBoxLayout(self.painel_detalhes_confrontante)
        layout_detalhes.setContentsMargins(8, 6, 8, 6)
        layout_detalhes.setSpacing(4)
        self.detalhes_origem_confrontantes = QLabel(
            "Origem: selecione uma feição no mapa."
        )
        self.detalhes_origem_confrontantes.setWordWrap(True)
        self.detalhes_origem_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout_detalhes.addWidget(self.detalhes_origem_confrontantes)
        self.detalhes_candidata_confrontantes = QLabel(
            "Resultado: selecione uma linha da tabela."
        )
        self.detalhes_candidata_confrontantes.setWordWrap(True)
        self.detalhes_candidata_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout_detalhes.addWidget(self.detalhes_candidata_confrontantes)
        layout.addWidget(self.painel_detalhes_confrontante)
        self.painel_detalhes_confrontante.hide()

        linha_tolerancia = QHBoxLayout()
        linha_tolerancia.addWidget(QLabel("Tolerância (m):"))
        self.tolerancia_confrontantes = QDoubleSpinBox()
        self.tolerancia_confrontantes.setRange(0.0, 5.0)
        self.tolerancia_confrontantes.setSingleStep(0.5)
        self.tolerancia_confrontantes.setDecimals(1)
        self.tolerancia_confrontantes.setValue(1.0)
        linha_tolerancia.addWidget(self.tolerancia_confrontantes)
        linha_tolerancia.addStretch(1)
        layout.addLayout(linha_tolerancia)

        self.botao_analisar_confrontantes = QPushButton(
            "Analisar possíveis confrontantes"
        )
        self.botao_analisar_confrontantes.setEnabled(False)
        self.botao_analisar_confrontantes.clicked.connect(
            self._analisar_confrontantes
        )
        layout.addWidget(self.botao_analisar_confrontantes)

        self.botao_exportar_confrontantes_csv = QPushButton(
            "Exportar resultados (CSV)"
        )
        self.botao_exportar_confrontantes_csv.setEnabled(False)
        self.botao_exportar_confrontantes_csv.clicked.connect(
            self._exportar_resultados_confrontantes_csv
        )
        layout.addWidget(self.botao_exportar_confrontantes_csv)

        self.botao_exportar_confrontantes_pdf = QPushButton(
            "Exportar relatório (PDF)"
        )
        self.botao_exportar_confrontantes_pdf.setEnabled(False)
        self.botao_exportar_confrontantes_pdf.clicked.connect(
            self._exportar_relatorio_confrontantes_pdf
        )
        layout.addWidget(self.botao_exportar_confrontantes_pdf)

        self.progresso_confrontantes = QProgressBar()
        self.progresso_confrontantes.setRange(0, 0)
        self.progresso_confrontantes.setTextVisible(False)
        self.progresso_confrontantes.hide()
        layout.addWidget(self.progresso_confrontantes)

        self.status_confrontantes = QLabel(
            "Selecione um imóvel CAR ou uma parcela SIGEF no mapa para "
            "iniciar."
        )
        self.status_confrontantes.setWordWrap(True)
        self.status_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.status_confrontantes)

        legenda = QVBoxLayout()
        linha_origem = QHBoxLayout()
        amostra_origem = QLabel()
        amostra_origem.setFixedSize(18, 12)
        amostra_origem.setStyleSheet(
            "background-color: transparent; border: 2px solid #886D4B;"
        )
        linha_origem.addWidget(amostra_origem, 0, Qt.AlignTop)
        texto_origem = QLabel(
            "<b>MARROM — IMÓVEL ANALISADO</b><br>"
            "Imóvel CAR ou parcela SIGEF selecionado para iniciar a consulta."
        )
        texto_origem.setWordWrap(True)
        texto_origem.setStyleSheet("font-size: 9px;")
        linha_origem.addWidget(texto_origem, 1)
        legenda.addLayout(linha_origem)

        grupo_status = QGroupBox("STATUS CADASTRAL — CAR / SIGEF")
        grade_status = QGridLayout(grupo_status)
        grade_status.setContentsMargins(6, 5, 6, 5)
        grade_status.setHorizontalSpacing(8)
        grade_status.setVerticalSpacing(3)
        itens_status = (
            ("SIGEF · CERTIFICADA", "#8DD3C7"),
            ("SIGEF · REGISTRADA", "#BEBADA"),
            ("SIGEF · TITULACAO", "#FFFFB3"),
            ("SIGEF · APROVACAO_FISCAL", "#FB8072"),
            ("CAR · Pendente", "#E8A39A"),
            ("CAR · Aguardando análise", "#E5C17B"),
            ("CAR · Outras condições", "#B5A4C8"),
        )
        for indice, (rotulo, cor) in enumerate(itens_status):
            linha = indice // 2
            coluna = (indice % 2) * 2
            amostra_status = QLabel()
            amostra_status.setFixedSize(13, 12)
            amostra_status.setStyleSheet(
                "background-color: {}; border: 1px solid #59645D;"
                .format(cor)
            )
            texto_status = QLabel(rotulo)
            texto_status.setWordWrap(True)
            texto_status.setStyleSheet("font-size: 8px;")
            grade_status.addWidget(amostra_status, linha, coluna)
            grade_status.addWidget(texto_status, linha, coluna + 1)
        legenda.addWidget(grupo_status)

        grupo_confrontantes = QGroupBox(
            "POSSÍVEIS CONFRONTANTES — IDENTIFICAÇÃO SET3"
        )
        layout_confrontantes = QVBoxLayout(grupo_confrontantes)
        layout_confrontantes.setContentsMargins(6, 5, 6, 5)
        layout_confrontantes.setSpacing(4)
        titulo_confrontantes = QLabel(
            "O número e a cor ligam cada resultado da tabela ao mapa e ao PDF."
        )
        titulo_confrontantes.setWordWrap(True)
        titulo_confrontantes.setStyleSheet("font-size: 9px;")
        layout_confrontantes.addWidget(titulo_confrontantes)
        cores_set3 = (
            "#8DD3C7",
            "#FFFFB3",
            "#BEBADA",
            "#FB8072",
            "#80B1D3",
        )
        linha_cores = QHBoxLayout()
        for indice, cor in enumerate(cores_set3, 1):
            amostra = QLabel("{:02d}".format(indice))
            amostra.setAlignment(Qt.AlignCenter)
            amostra.setFixedSize(28, 17)
            amostra.setStyleSheet(
                "background-color: {}; color: #263238; "
                "border: 1px solid #59645D; font-size: 8px;"
                .format(cor)
            )
            linha_cores.addWidget(amostra)
        linha_cores.addStretch(1)
        layout_confrontantes.addLayout(linha_cores)
        descricao_confrontantes = QLabel(
            "Resultados acima de 05 continuam a paleta Set3. As relações "
            "podem ser limite compartilhado, contato pontual, proximidade "
            "ou sobreposição; não confirmam confrontação jurídica."
        )
        descricao_confrontantes.setWordWrap(True)
        descricao_confrontantes.setStyleSheet("font-size: 9px;")
        layout_confrontantes.addWidget(descricao_confrontantes)
        legenda.addWidget(grupo_confrontantes)
        aviso_cores = QLabel(
            "As cores identificam as geometrias selecionadas, não a "
            "situação cadastral ou jurídica dos imóveis."
        )
        aviso_cores.setWordWrap(True)
        aviso_cores.setStyleSheet("font-size: 9px;")
        legenda.addWidget(aviso_cores)
        layout.addLayout(legenda)

        self.botao_detalhes_tecnicos_confrontantes = QPushButton(
            "Mostrar detalhes técnicos"
        )
        self.botao_detalhes_tecnicos_confrontantes.setCheckable(True)
        self.botao_detalhes_tecnicos_confrontantes.toggled.connect(
            self._alternar_detalhes_tecnicos_confrontantes
        )
        layout.addWidget(self.botao_detalhes_tecnicos_confrontantes)
        self.detalhes_tecnicos_confrontantes = QLabel()
        self.detalhes_tecnicos_confrontantes.setWordWrap(True)
        self.detalhes_tecnicos_confrontantes.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        self.detalhes_tecnicos_confrontantes.setStyleSheet(
            "font-size: 9px;"
        )
        self.detalhes_tecnicos_confrontantes.hide()
        layout.addWidget(self.detalhes_tecnicos_confrontantes)

        self.tabela_confrontantes = QTableWidget(0, 7)
        self.tabela_confrontantes.setHorizontalHeaderLabels(
            (
                "Fonte",
                "Matrícula",
                "Fazenda / denominação",
                "CNS do cartório",
                "Nº / cor",
                "Relação espacial",
                "Distância mínima (m)",
            )
        )
        self.tabela_confrontantes.setEditTriggers(
            QTableWidget.NoEditTriggers
        )
        self.tabela_confrontantes.setSelectionBehavior(
            QTableWidget.SelectRows
        )
        self.tabela_confrontantes.setSelectionMode(
            QTableWidget.SingleSelection
        )
        self.tabela_confrontantes.setWordWrap(True)
        self.tabela_confrontantes.setMinimumHeight(180)
        self.tabela_confrontantes.setAlternatingRowColors(True)
        self.tabela_confrontantes.verticalHeader().hide()
        self.tabela_confrontantes.setHorizontalScrollBarPolicy(
            Qt.ScrollBarAsNeeded
        )
        self.tabela_confrontantes.horizontalHeader().setSectionResizeMode(
            QHeaderView.Interactive
        )
        larguras_minimas = (52, 82, 112, 82, 48, 112, 96)
        for coluna, largura in enumerate(larguras_minimas):
            self.tabela_confrontantes.setColumnWidth(coluna, largura)
        dicas_colunas = (
            "Fonte do cadastro: CAR ou SIGEF.",
            "Matrícula disponível na fonte SIGEF.",
            "Nome ou denominação disponível na fonte SIGEF.",
            "CNS do cartório, quando disponível na fonte SIGEF.",
            "Número e cor correspondem ao resultado no mapa e no PDF.",
            "Tipo de relação geométrica identificada.",
            "Distância mínima calculada, em metros.",
        )
        for coluna, dica in enumerate(dicas_colunas):
            self.tabela_confrontantes.horizontalHeaderItem(
                coluna
            ).setToolTip(dica)
        self.tabela_confrontantes.currentCellChanged.connect(
            self._ao_selecionar_linha_confrontante
        )
        layout.addWidget(self.tabela_confrontantes)
        layout.addStretch(1)
        return aba

    def _criar_aba_dados(self):
        aba = QWidget()
        layout = QVBoxLayout(aba)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        titulo = QLabel("Fontes e atualizações")
        titulo.setObjectName("tituloSecaoGeoCAR")
        layout.addWidget(titulo)

        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(6)
        informacoes = (
            ("Fonte:", "source_name"),
            ("Abrangência:", "state"),
            ("Tema:", "dataset_theme"),
            ("Arquivo:", "local_filename"),
            ("Data do download:", "downloaded_at_utc"),
            ("Atualização oficial:", "official_update_date"),
            ("Tamanho do arquivo:", "file_size_bytes"),
        )
        self.valores_metadados = {}
        for linha, (rotulo, campo) in enumerate(informacoes):
            grade.addWidget(QLabel(rotulo), linha, 0)
            valor = QLabel("Não disponível")
            valor.setWordWrap(True)
            valor.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grade.addWidget(valor, linha, 1)
            self.valores_metadados[campo] = valor

        linha_hash = len(informacoes)
        grade.addWidget(QLabel("SHA-256 registrado:"), linha_hash, 0)
        linha_hash_widget = QWidget()
        layout_hash = QHBoxLayout(linha_hash_widget)
        layout_hash.setContentsMargins(0, 0, 0, 0)
        layout_hash.setSpacing(6)
        self.valor_sha256 = QLabel("Não registrado")
        self.valor_sha256.setWordWrap(True)
        self.valor_sha256.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout_hash.addWidget(self.valor_sha256, 1)
        self.botao_copiar_sha256 = QPushButton("Copiar SHA-256")
        self.botao_copiar_sha256.setEnabled(False)
        self.botao_copiar_sha256.clicked.connect(
            self._copiar_sha256_registrado
        )
        layout_hash.addWidget(self.botao_copiar_sha256)
        grade.addWidget(linha_hash_widget, linha_hash, 1)

        layout.addLayout(grade)
        self.aviso_manifesto = QLabel()
        self.aviso_manifesto.setWordWrap(True)
        self.aviso_manifesto.setStyleSheet("color: #666666; font-size: 9px;")
        self.aviso_manifesto.hide()
        layout.addWidget(self.aviso_manifesto)
        self._carregar_metadados_locais()

        self.botao_verificar_atualizacoes = QPushButton(
            "Verificar atualizações"
        )
        self.botao_verificar_atualizacoes.clicked.connect(
            self._iniciar_verificacao_atualizacoes
        )
        layout.addWidget(self.botao_verificar_atualizacoes)
        self.resultado_verificacao_atualizacao = QLabel(
            "Verificação sob demanda; ainda não consultada."
        )
        self.resultado_verificacao_atualizacao.setWordWrap(True)
        self.resultado_verificacao_atualizacao.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.resultado_verificacao_atualizacao)

        self.botao_verificar_integridade = QPushButton(
            "Verificar integridade"
        )
        self.botao_verificar_integridade.clicked.connect(
            self._iniciar_verificacao_integridade
        )
        layout.addWidget(self.botao_verificar_integridade)
        self.resultado_verificacao_integridade = QLabel(
            "Verificação sob demanda; ainda não executada."
        )
        self.resultado_verificacao_integridade.setWordWrap(True)
        self.resultado_verificacao_integridade.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout.addWidget(self.resultado_verificacao_integridade)

        botao_portal = QPushButton("Consultar portal oficial")
        botao_portal.clicked.connect(self._abrir_portal_oficial)
        layout.addWidget(botao_portal)
        layout.addStretch(1)
        return aba

    def _carregar_metadados_locais(self):
        try:
            ler_manifesto = _obter_funcao_leitura_manifesto()
            manifesto = ler_manifesto()
        except (ImportError, OSError, ValueError) as erro:
            print(
                "GeoCAR - SC: não foi possível ler o manifesto local: "
                "{}".format(erro)
            )
            self.aviso_manifesto.setText(
                "Metadados locais indisponíveis."
            )
            self.aviso_manifesto.show()
            return

        tamanho_bytes = manifesto["file_size_bytes"]
        if tamanho_bytes is None:
            tamanho_formatado = "Não registrado"
        else:
            tamanho_mib = tamanho_bytes / (1024 ** 2)
            tamanho_formatado = "{:.2f} MiB".format(
                tamanho_mib
            ).replace(".", ",")

        abrangencia = {
            "SC": "Santa Catarina",
        }.get(manifesto["state"], manifesto["state"])
        valores = {
            "source_name": manifesto["source_name"],
            "state": abrangencia,
            "dataset_theme": manifesto["dataset_theme"],
            "local_filename": manifesto["local_filename"],
            "downloaded_at_utc": (
                manifesto["downloaded_at_utc"] or "Não registrada"
            ),
            "official_update_date": (
                manifesto["official_update_date"] or "Não verificada"
            ),
            "file_size_bytes": tamanho_formatado,
        }
        for campo, valor in valores.items():
            self.valores_metadados[campo].setText(valor)

        sha256 = manifesto["sha256"]
        self.valor_sha256.setText(sha256 or "Não registrado")
        self.botao_copiar_sha256.setEnabled(bool(sha256))

    def _carregar_parcelas_sigef(self):
        try:
            carregar_camada_sigef = _obter_funcao_carregamento_sigef()
            resultado = carregar_camada_sigef(_CAMINHO_SIGEF)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as erro:
            self.status_sigef.setText(
                "Erro ao carregar parcelas SIGEF: {}".format(erro)
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        if not isinstance(resultado, dict) or not resultado.get("sucesso"):
            mensagem = (
                resultado.get("mensagem")
                if isinstance(resultado, dict)
                else None
            )
            self.status_sigef.setText(
                "Não foi possível carregar parcelas SIGEF: {}".format(
                    mensagem or "resultado inválido do carregador."
                )
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        camada = resultado.get("camada")
        projeto = QgsProject.instance()
        if (
            camada is None
            or not camada.isValid()
            or projeto.mapLayer(camada.id()) is None
        ):
            self.status_sigef.setText(
                "O carregador não retornou uma camada SIGEF válida no "
                "projeto."
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        mensagem_simbologia = ""
        try:
            aplicar_simbologia_sigef = _obter_funcao_simbologia_sigef()
            aplicar_simbologia_sigef(camada)
        except (ImportError, RuntimeError, TypeError, ValueError) as erro:
            mensagem_simbologia = (
                " Não foi possível aplicar a simbologia SIGEF: {}.".format(
                    erro
                )
            )

        try:
            (
                carregar_municipios_ibge,
                listar_municipios_ibge,
                _exibir_limite,
                _garantir_limite,
                _remover_limite,
                obter_camada_auxiliar,
                _codigo_limite,
                _visibilidade_auxiliar,
            ) = _obter_funcoes_municipios_ibge()
            dados_malha = carregar_municipios_ibge()
            camada_ibge = dados_malha["camada"]
            municipios = listar_municipios_ibge(camada_ibge)
            (
                aplicar_filtro_municipal,
                _limpar_filtro_municipal,
                _listar_codigos,
                obter_resumo_filtrado,
                obter_subset_base,
                validar_correspondencia_codigos,
            ) = _obter_funcoes_filtro_sigef()
            municipios_validos = validar_correspondencia_codigos(
                camada,
                municipios,
            )
            subset_base = obter_subset_base(camada)
            resumo = obter_resumo_filtrado(camada)
            auxiliar = obter_camada_auxiliar(projeto)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as erro:
            self.status_sigef.setText(
                "A camada SIGEF foi carregada, mas não foi possível "
                "preparar o filtro IBGE: {}.".format(erro)
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            self.camada_sigef = camada
            self._municipios_ibge = []
            self.camada_municipios_ibge = None
            self.botao_consultar_sigef.setEnabled(True)
            self.seletor_municipio_sigef.setEnabled(False)
            self.botao_aplicar_filtro_sigef.setEnabled(False)
            self.botao_limpar_filtro_sigef.setEnabled(True)
            self._atualizar_controles_confrontantes()
            return

        self.camada_sigef = camada
        self.camada_municipios_ibge = camada_ibge
        self._municipios_ibge = municipios_validos
        self._subset_sigef_original = subset_base
        self._camada_limite_sigef = auxiliar
        self._atualizar_controles_confrontantes()
        codigo_selecionado = camada.customProperty(
            "geocar/sigef/cd_mun",
            None,
        )
        if codigo_selecionado is None and auxiliar is not None:
            _, _, _, _, _, _, codigo_auxiliar, _ = (
                _obter_funcoes_municipios_ibge()
            )
            codigo_selecionado = codigo_auxiliar(auxiliar)
        codigo_selecionado = (
            str(codigo_selecionado)
            if codigo_selecionado is not None
            else None
        )

        self.seletor_municipio_sigef.blockSignals(True)
        self.seletor_municipio_sigef.clear()
        self.seletor_municipio_sigef.addItem(
            "Selecione um município",
            None,
        )
        for codigo, nome in municipios_validos:
            self.seletor_municipio_sigef.addItem(nome, codigo)
        indice = self.seletor_municipio_sigef.findData(codigo_selecionado)
        if indice >= 0:
            self.seletor_municipio_sigef.setCurrentIndex(indice)
        else:
            self.seletor_municipio_sigef.setCurrentIndex(0)
        self.seletor_municipio_sigef.blockSignals(False)

        disponivel = bool(municipios_validos)
        self.seletor_municipio_sigef.setEnabled(disponivel)
        self.botao_aplicar_filtro_sigef.setEnabled(disponivel)
        self.botao_limpar_filtro_sigef.setEnabled(True)
        self.botao_consultar_sigef.setEnabled(True)
        nome_fonte = dados_malha["mensagem"]
        if nome_fonte:
            nome_fonte = " " + nome_fonte
        prefixo = resultado.get(
            "mensagem",
            "Camada SIGEF carregada.",
        ) + nome_fonte + mensagem_simbologia
        if codigo_selecionado:
            nome = dict(municipios_validos).get(
                codigo_selecionado,
                codigo_selecionado,
            )
            prefixo += " Filtro municipal ativo: {}.".format(nome)
        self.status_sigef.setStyleSheet("color: #4A5560;")
        self.status_sigef.setText(
            self._formatar_resumo_sigef(prefixo, resumo)
        )
        if self.abas.currentIndex() == 1:
            self._ativar_visualizacao_sigef()
        self._atualizar_controles_analise()
        if self.abas.currentIndex() == 2:
            self.status_analise.setText(
                "Camada SIGEF disponível. Selecione um município e um "
                "imóvel CAR para consultar."
            )
            self.status_analise.setStyleSheet("color: #4A5560;")

    def _atualizar_simbologia_sigef(self):
        try:
            aplicar_simbologia_sigef = _obter_funcao_simbologia_sigef()
            aplicar_simbologia_sigef(self.camada_sigef)
        except (ImportError, RuntimeError, TypeError, ValueError) as erro:
            return " A simbologia SIGEF não pôde ser atualizada: {}.".format(
                erro
            )
        return ""

    def _visibilidade_camada(self, camada):
        if camada is None:
            return None
        try:
            if QgsProject.instance().mapLayer(camada.id()) is None:
                return None
            no = QgsProject.instance().layerTreeRoot().findLayer(
                camada.id()
            )
            return no.itemVisibilityChecked() if no is not None else None
        except (RuntimeError, TypeError):
            return None

    def _definir_visibilidade_camada(self, camada, visivel):
        if camada is None:
            return False
        try:
            if QgsProject.instance().mapLayer(camada.id()) is None:
                return False
            no = QgsProject.instance().layerTreeRoot().findLayer(
                camada.id()
            )
            if no is None:
                return False
            no.setItemVisibilityChecked(bool(visivel))
            camada.triggerRepaint()
            return True
        except (RuntimeError, TypeError):
            return False

    def _ativar_visualizacao_sigef(self):
        if self._restaurando_visibilidade_sigef:
            return
        try:
            projeto = QgsProject.instance()
            if (
                self.camada_sigef is None
                or not self.camada_sigef.isValid()
                or projeto.mapLayer(self.camada_sigef.id()) is None
            ):
                return

            if self._visibilidade_sigef_antes is None:
                self._visibilidade_sigef_antes = (
                    self._visibilidade_camada(self.camada_sigef)
                )

            camada_car = self.camada_car
            if (
                camada_car is not None
                and projeto.mapLayer(camada_car.id()) is not None
                and camada_car.id() not in self._visibilidade_car_temporaria
            ):
                visibilidade = self._visibilidade_camada(camada_car)
                if visibilidade is not None:
                    self._visibilidade_car_temporaria[
                        camada_car.id()
                    ] = visibilidade
                    self._definir_visibilidade_camada(camada_car, False)

            self._definir_visibilidade_camada(self.camada_sigef, True)
            (
                _carregar,
                _listar,
                _exibir,
                garantir_limite_acima_sigef,
                _remover,
                obter_camada_auxiliar,
                _codigo,
                visibilidade_auxiliar_anterior,
            ) = _obter_funcoes_municipios_ibge()
            auxiliar = obter_camada_auxiliar(projeto)
            self._camada_limite_sigef = auxiliar
            if auxiliar is not None:
                if self._visibilidade_limite_sigef_antes is None:
                    self._visibilidade_limite_sigef_antes = (
                        visibilidade_auxiliar_anterior(auxiliar)
                    )
                self._camada_limite_sigef = (
                    garantir_limite_acima_sigef(self.camada_sigef, projeto)
                )
        except (
            ImportError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self.status_sigef.setText(
                "Não foi possível preparar a visualização SIGEF: "
                "{}.".format(erro)
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")

    def _restaurar_visualizacao_sigef(self):
        if self._restaurando_visibilidade_sigef:
            return
        self._restaurando_visibilidade_sigef = True
        try:
            for identificador, visivel in (
                self._visibilidade_car_temporaria.items()
            ):
                camada = QgsProject.instance().mapLayer(identificador)
                if camada is not None:
                    self._definir_visibilidade_camada(camada, visivel)
            self._visibilidade_car_temporaria.clear()

            if self._visibilidade_sigef_antes is not None:
                self._definir_visibilidade_camada(
                    self.camada_sigef,
                    self._visibilidade_sigef_antes,
                )
            self._visibilidade_sigef_antes = None

            if self._visibilidade_limite_sigef_antes is not None:
                auxiliar = self._camada_limite_sigef
                if (
                    auxiliar is not None
                    and QgsProject.instance().mapLayer(auxiliar.id())
                    is not None
                ):
                    self._definir_visibilidade_camada(
                        auxiliar,
                        self._visibilidade_limite_sigef_antes,
                    )
            self._visibilidade_limite_sigef_antes = None
        except (
            ImportError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            print(
                "GeoCAR - SC: não foi possível restaurar a visibilidade "
                "anterior do SIGEF/CAR: {}".format(erro)
            )
        finally:
            self._restaurando_visibilidade_sigef = False

    def _ao_alterar_aba(self, indice):
        if indice != 2 and self._ferramenta_selecao_analise is not None:
            self._desativar_selecao_car_analise(restaurar=True)
        if indice != 2 and self._destaque_parcelas_analise is not None:
            self._destaque_parcelas_analise.limpar()
        if indice != 2:
            self._limpar_resultados_intersecoes(
                limpar_imovel=True,
                atualizar_status=True,
            )
        if indice != 3:
            self._desativar_selecao_confrontantes(restaurar=True)
            self._limpar_destaques_confrontantes()

        if indice == 1:
            self._ativar_visualizacao_sigef()
            return

        if self.ferramenta_identificacao_sigef is not None:
            self._desativar_consulta_sigef(restaurar=True)
        self._restaurar_visualizacao_sigef()
        if indice == 2:
            self._preparar_aba_analise()
        elif indice == 3:
            self._atualizar_controles_confrontantes()

    def _preparar_aba_analise(self):
        if not self._municipios_analise:
            try:
                (
                    carregar_municipios_ibge,
                    listar_municipios_ibge,
                    _exibir,
                    _garantir,
                    _remover,
                    _obter_auxiliar,
                    _codigo_auxiliar,
                    _visibilidade,
                ) = _obter_funcoes_municipios_ibge()
                dados_malha = carregar_municipios_ibge()
                self._municipios_analise = listar_municipios_ibge(
                    dados_malha["camada"]
                )
            except (
                ImportError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as erro:
                self.status_analise.setText(
                    "Não foi possível carregar a lista oficial de "
                    "municípios IBGE: {}.".format(erro)
                )
                self.status_analise.setStyleSheet("color: #8B1E1E;")
                return

            self.seletor_municipio_analise.blockSignals(True)
            self.seletor_municipio_analise.clear()
            self.seletor_municipio_analise.addItem(
                "Selecione um município",
                None,
            )
            for codigo, nome in self._municipios_analise:
                self.seletor_municipio_analise.addItem(nome, codigo)
            self.seletor_municipio_analise.blockSignals(False)
            self.seletor_municipio_analise.setEnabled(True)

        self._atualizar_controles_analise()
        if self.camada_sigef is None:
            self.status_analise.setText(
                "Carregue a camada SIGEF pelo botão abaixo ou na aba "
                "SIGEF. A análise não carrega dados automaticamente."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
        elif self.camada_car is None:
            self.status_analise.setText(
                "Carregue os imóveis estaduais na aba CAR antes de "
                "selecionar um imóvel para análise."
            )

    def _atualizar_controles_analise(self):
        codigo = self.seletor_municipio_analise.currentData()
        sigef_disponivel = (
            self.camada_sigef is not None
            and self.camada_sigef.isValid()
            and str(codigo) in dict(self._municipios_ibge)
        )
        car_disponivel = (
            self.camada_car is not None
            and self.camada_car.isValid()
            and QgsProject.instance().mapLayer(self.camada_car.id())
            is not None
        )
        self.botao_selecionar_car_analise.setEnabled(
            bool(codigo) and car_disponivel and sigef_disponivel
        )
        self.botao_consultar_intersecoes.setEnabled(
            self._feicao_car_analise is not None
            and car_disponivel
            and sigef_disponivel
        )

    def _ao_mudar_municipio_analise(self, _indice):
        if self._ferramenta_selecao_analise is not None:
            self._desativar_selecao_car_analise(restaurar=True)
        self._codigo_municipio_analise = None
        self._limpar_resultados_intersecoes(limpar_imovel=True)
        self.status_analise.setText(
            "Município alterado. Selecione novamente o imóvel CAR."
        )
        self.status_analise.setStyleSheet("color: #4A5560;")
        self._atualizar_controles_analise()

    def _limpar_resultados_intersecoes(
        self,
        limpar_imovel=False,
        atualizar_status=False,
    ):
        self._resultados_intersecoes = []
        self._resultado_analise_exportacao = None
        self._contexto_analise_exportacao = None
        self.botao_exportar_analise_csv.setEnabled(False)
        self.tabela_intersecoes.blockSignals(True)
        self.tabela_intersecoes.setRowCount(0)
        self.tabela_intersecoes.blockSignals(False)
        if self._destaque_parcelas_analise is not None:
            self._destaque_parcelas_analise.limpar()
        self.resumo_cobertura_analise.setText(
            "Cobertura total: ainda não calculada."
        )
        self.resumo_diagnostico_analise.setText(
            "Diagnóstico: nenhuma consulta foi executada."
        )
        self.resumo_diagnostico_analise.setText(
            "Diagnóstico: nenhuma consulta foi executada."
        )
        if limpar_imovel:
            self._feicao_car_analise = None
            self.identificador_car_analise.setText(
                "Imóvel CAR: não selecionado"
            )
        if atualizar_status:
            self.status_analise.setText(
                "A análise será executada somente quando solicitada."
            )

    @staticmethod
    def _normalizar_nome_analise(nome):
        sem_acentos = "".join(
            caractere
            for caractere in unicodedata.normalize("NFKD", str(nome))
            if not unicodedata.combining(caractere)
        )
        return " ".join(sem_acentos.casefold().split())

    def _alternar_selecao_car_analise(self, ativar):
        if ativar:
            self._ativar_selecao_car_analise()
        else:
            self._desativar_selecao_car_analise(restaurar=True)

    def _ativar_selecao_car_analise(self):
        self._preparar_aba_analise()
        codigo = self.seletor_municipio_analise.currentData()
        if not codigo:
            self._desativar_selecao_car_analise(restaurar=False)
            self.status_analise.setText(
                "Selecione um município oficial IBGE antes de selecionar "
                "o imóvel."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
            return
        if self.camada_car is None or not self.camada_car.isValid():
            self._desativar_selecao_car_analise(restaurar=False)
            self.status_analise.setText(
                "Carregue a camada CAR na aba CAR antes da seleção."
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            return
        if (
            self.camada_sigef is None
            or str(codigo) not in dict(self._municipios_ibge)
        ):
            self._desativar_selecao_car_analise(restaurar=False)
            self.status_analise.setText(
                "Carregue SIGEF e escolha um município com código "
                "validado na base para prosseguir."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
            return

        canvas = self.iface.mapCanvas()
        ferramenta_atual = canvas.mapTool()
        if ferramenta_atual in (
            self.ferramenta_identificacao,
            self.ferramenta_identificacao_sigef,
        ):
            self._desativar_selecao_car_analise(restaurar=False)
            self.status_analise.setText(
                "Desative primeiro a ferramenta de identificação CAR ou "
                "SIGEF na respectiva aba."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
            return

        try:
            (
                _analisador,
                classe_destaque,
                classe_ferramenta,
            ) = _obter_componentes_analise_espacial()
            if self._destaque_parcelas_analise is None:
                self._destaque_parcelas_analise = classe_destaque(canvas)
                self._estado_destaque_analise["destaque"] = (
                    self._destaque_parcelas_analise
                )
            ferramenta = classe_ferramenta(
                canvas,
                self.camada_car,
                self._ao_selecionar_car_analise,
                self._erro_selecao_car_analise,
            )
            self._ferramenta_anterior_analise = ferramenta_atual
            self._ferramenta_selecao_analise = ferramenta
            self._estado_ferramenta_analise.update(
                {
                    "canvas": canvas,
                    "ferramenta": ferramenta,
                    "ferramenta_anterior": ferramenta_atual,
                }
            )
            canvas.setMapTool(ferramenta)
        except (
            ImportError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self._desativar_selecao_car_analise(restaurar=False)
            self.status_analise.setText(
                "Não foi possível ativar a seleção CAR: {}.".format(erro)
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            return

        self._codigo_municipio_analise = str(codigo)
        self.status_analise.setText(
            "Seleção ativa. Clique em um imóvel CAR pertencente a {}."
            .format(dict(self._municipios_analise).get(str(codigo), codigo))
        )
        self.status_analise.setStyleSheet("color: #4A5560;")
        self._atualizar_estado_botao_selecao_analise(True)

    def _atualizar_estado_botao_selecao_analise(self, ativo):
        self.botao_selecionar_car_analise.blockSignals(True)
        self.botao_selecionar_car_analise.setChecked(ativo)
        self.botao_selecionar_car_analise.setText(
            "Desativar seleção CAR"
            if ativo
            else "Selecionar imóvel CAR no mapa"
        )
        self.botao_selecionar_car_analise.blockSignals(False)

    def _desativar_selecao_car_analise(self, restaurar):
        ferramenta = self._ferramenta_selecao_analise
        anterior = self._ferramenta_anterior_analise
        self._ferramenta_selecao_analise = None
        self._ferramenta_anterior_analise = None
        self._estado_ferramenta_analise.clear()
        self._atualizar_estado_botao_selecao_analise(False)
        if ferramenta is None:
            return

        ferramenta.liberar()
        if restaurar and self.iface is not None:
            canvas = self.iface.mapCanvas()
            try:
                if canvas.mapTool() is ferramenta:
                    if anterior is not None:
                        canvas.setMapTool(anterior)
                    else:
                        canvas.unsetMapTool(ferramenta)
            except (RuntimeError, TypeError) as erro:
                print(
                    "GeoCAR - SC: não foi possível restaurar a ferramenta "
                    "anterior à seleção de análise: {}".format(erro)
                )
        ferramenta.deleteLater()

    def _erro_selecao_car_analise(self, mensagem):
        self.status_analise.setText(mensagem)
        self.status_analise.setStyleSheet("color: #8B1E1E;")

    def _ao_selecionar_car_analise(self, feicoes):
        self._limpar_resultados_intersecoes(limpar_imovel=True)
        if not feicoes:
            self.status_analise.setText(
                "Nenhum imóvel CAR identificado neste ponto."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
            self._atualizar_controles_analise()
            return
        if len(feicoes) > 1:
            opcoes = []
            for feicao in feicoes:
                identificador = feicao.attribute("cod_imovel")
                opcoes.append(
                    "Feição {} — {}".format(
                        feicao.id(),
                        identificador
                        if not self._valor_nulo(identificador)
                        and str(identificador).strip()
                        else "Código CAR não informado",
                    )
                )
            opcao, confirmado = QInputDialog.getItem(
                self,
                "Imóveis CAR sobrepostos",
                "Escolha o imóvel CAR para a consulta espacial:",
                opcoes,
                0,
                False,
            )
            if not confirmado:
                self._atualizar_controles_analise()
                return
            feicao = feicoes[opcoes.index(opcao)]
        else:
            feicao = feicoes[0]

        codigo = self.seletor_municipio_analise.currentData()
        nome_selecionado = dict(self._municipios_analise).get(
            str(codigo),
            "",
        )
        indice_municipio = self.camada_car.fields().indexFromName(
            "municipio"
        )
        municipio_car = (
            feicao.attribute("municipio")
            if indice_municipio != -1
            else None
        )
        if (
            municipio_car is None
            or self._normalizar_nome_analise(municipio_car)
            != self._normalizar_nome_analise(nome_selecionado)
        ):
            self.status_analise.setText(
                "O imóvel selecionado não corresponde ao município IBGE "
                "escolhido. Selecione um imóvel do município informado."
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            self._atualizar_controles_analise()
            return

        self._feicao_car_analise = feicao
        self._codigo_municipio_analise = str(codigo)
        self.identificador_car_analise.setText(
            "Imóvel CAR: {}".format(
                self._texto_analise(feicao.attribute("cod_imovel"))
            )
        )
        if self._destaque_parcelas_analise is not None:
            try:
                self._destaque_parcelas_analise.mostrar_imovel_car(
                    self.camada_car,
                    feicao,
                )
            except (RuntimeError, TypeError, ValueError) as erro:
                self.status_analise.setText(
                    "Imóvel selecionado, mas o destaque visual falhou: "
                    "{}.".format(erro)
                )
                self.status_analise.setStyleSheet("color: #765B00;")
                self._feicao_car_analise = feicao
                self._codigo_municipio_analise = str(codigo)
                self._atualizar_controles_analise()
                return
        self.status_analise.setText(
            "Imóvel CAR selecionado: {}. Clique em Consultar interseções "
            "para executar a análise.".format(
                feicao.attribute("cod_imovel")
            )
        )
        self.status_analise.setStyleSheet("color: #4A5560;")
        self._atualizar_controles_analise()

    @staticmethod
    def _formatar_numero_analise(valor, casas=4):
        return (
            "{:,.{precisao}f}".format(valor, precisao=casas)
            .replace(",", "\0")
            .replace(".", ",")
            .replace("\0", ".")
        )

    @classmethod
    def _formatar_medida_analise(cls, valor, casas, unidade):
        texto = cls._formatar_numero_analise(valor, casas)
        if valor > 0 and float(texto.replace(".", "").replace(",", ".")) == 0:
            limite = cls._formatar_numero_analise(10 ** -casas, casas)
            return "< {} {}".format(limite, unidade)
        return "{} {}".format(texto, unidade)

    def _texto_analise(self, valor):
        if self._valor_nulo(valor) or not str(valor).strip():
            return "Não informado"
        return str(valor)

    def _ao_selecionar_linha_intersecao(
        self,
        linha,
        _coluna,
        _linha_anterior,
        _coluna_anterior,
    ):
        if (
            linha < 0
            or linha >= len(self._resultados_intersecoes)
            or self._feicao_car_analise is None
            or self._destaque_parcelas_analise is None
        ):
            if self._destaque_parcelas_analise is not None:
                self._destaque_parcelas_analise.limpar()
            return
        try:
            self._destaque_parcelas_analise.mostrar_resultado(
                self._feicao_car_analise.geometry(),
                self.camada_car,
                self._resultados_intersecoes[linha],
                self.camada_sigef,
            )
        except (RuntimeError, TypeError, ValueError) as erro:
            self.status_analise.setText(
                "A linha foi selecionada, mas não foi possível destacar "
                "as geometrias: {}.".format(erro)
            )
            self.status_analise.setStyleSheet("color: #765B00;")

    def _consultar_intersecoes(self):
        feicao = self._feicao_car_analise
        codigo = self.seletor_municipio_analise.currentData()
        if feicao is None or codigo is None:
            self.status_analise.setText(
                "Selecione um município e um imóvel CAR antes da consulta."
            )
            self.status_analise.setStyleSheet("color: #765B00;")
            return
        if self.camada_sigef is None or not self.camada_sigef.isValid():
            self.status_analise.setText(
                "Carregue uma camada SIGEF válida antes da consulta."
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            return
        if str(codigo) not in dict(self._municipios_ibge):
            self.status_analise.setText(
                "O código municipal não foi validado na base SIGEF."
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            return

        self._limpar_resultados_intersecoes(limpar_imovel=False)
        self.status_analise.setText(
            "Consultando parcelas SIGEF na extensão do imóvel..."
        )
        self.status_analise.setStyleSheet("color: #4A5560;")
        try:
            classe_analisador, _destaque, _ferramenta = (
                _obter_componentes_analise_espacial()
            )
            if self._analisador_espacial is None:
                self._analisador_espacial = classe_analisador(
                    self.camada_sigef
                )
            resultado = self._analisador_espacial.consultar(
                feicao,
                self.camada_car,
                str(codigo),
            )
        except (
            QgsCsException,
            ImportError,
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self.status_analise.setText(
                "A consulta espacial não foi concluída: {}.".format(erro)
            )
            self.status_analise.setStyleSheet("color: #8B1E1E;")
            self.resumo_diagnostico_analise.setText(
                "Consulta interrompida antes da análise das candidatas. "
                "Consulte o console Python do QGIS para o diagnóstico "
                "técnico, se disponível."
            )
            return

        resultados = resultado["resultados"]
        self._resultados_intersecoes = resultados
        self._resultado_analise_exportacao = resultado
        self._contexto_analise_exportacao = {
            "identificador_car": self._texto_analise(
                self._feicao_car_analise.attribute("cod_imovel")
            ),
            "codigo_municipio": str(
                self._codigo_municipio_analise or ""
            ),
            "municipio": dict(self._municipios_analise).get(
                str(self._codigo_municipio_analise),
                "",
            ),
        }
        self.botao_exportar_analise_csv.setEnabled(True)
        self.tabela_intersecoes.blockSignals(True)
        self.tabela_intersecoes.setRowCount(len(resultados))
        for linha, item in enumerate(resultados):
            valores = (
                self._texto_analise(item["parcela_codigo"]),
                self._texto_analise(item["status"]),
                item["tipo_relacao"],
                self._formatar_medida_analise(
                    item["area_intersecao_m2"],
                    6,
                    "m²",
                ),
                self._formatar_medida_analise(
                    item["area_intersecao_ha"],
                    8,
                    "ha",
                ),
                self._formatar_medida_analise(
                    item["percentual_car"],
                    4,
                    "%",
                ),
            )
            for coluna, valor in enumerate(valores):
                self.tabela_intersecoes.setItem(
                    linha,
                    coluna,
                    QTableWidgetItem(str(valor)),
                )
        self.tabela_intersecoes.blockSignals(False)

        status = (
            "Consulta concluída: {} interseção(ões). Áreas em {}. "
            "Percentuais apresentados individualmente por parcela; "
            "não devem ser somados.".format(
                len(resultados),
                resultado["crs_area"],
            )
        )
        candidatas_falharam = resultado["candidatas_falharam"]
        falhas_por_etapa = resultado["falhas_por_etapa"]
        resumo_diagnostico = (
            "Diagnóstico — candidatas examinadas após os filtros "
            "municipal e espacial: {}. Interseções com área positiva: {}. "
            "Contatos sem área: {} (lineares: {}; pontuais: {}). "
            "Candidatas com falha: {}."
        ).format(
            resultado["candidatas_examinadas"],
            resultado["intersecoes_area"],
            resultado["contatos_lineares"]
            + resultado["contatos_pontuais"],
            resultado["contatos_lineares"],
            resultado["contatos_pontuais"],
            candidatas_falharam,
        )
        if falhas_por_etapa:
            resumo_diagnostico += " Etapas: {}".format(
                "; ".join(
                    "{}: {}".format(etapa, quantidade)
                    for etapa, quantidade in sorted(
                        falhas_por_etapa.items()
                    )
                )
            )
        if resultado["falha_uniao"]:
            resumo_diagnostico += (
                " Falha na união da cobertura total: {}."
            ).format(resultado["falha_uniao_total"])
        self.resumo_diagnostico_analise.setText(resumo_diagnostico)
        incompletas = candidatas_falharam
        if incompletas:
            status += (
                " Resultado parcial: {} candidata(s) falharam; consulte "
                "o resumo diagnóstico e o console Python do QGIS."
            ).format(incompletas)
        elif not resultados:
            status += " Nenhuma interseção geométrica foi encontrada."
        if resultado["cobertura_confiavel"]:
            self.resumo_cobertura_analise.setText(
                "Cobertura total (união das porções com área positiva): "
                "{}; {} da área geométrica CAR.".format(
                    self._formatar_medida_analise(
                        resultado["cobertura_area_ha"],
                        8,
                        "ha",
                    ),
                    self._formatar_medida_analise(
                        resultado["cobertura_percentual"],
                        4,
                        "%",
                    ),
                )
            )
        else:
            self.resumo_cobertura_analise.setText(
                "Cobertura total inconclusiva: houve geometrias inválidas, "
                "falhas de operação ou erro na união. Não há percentual "
                "confiável para apresentar."
            )
        if resultado["falha_uniao"]:
            status += (
                " A cobertura total não pôde ser calculada com segurança "
                "pela união das interseções."
            )
        elif not resultado["cobertura_confiavel"]:
            status += (
                " A cobertura total é inconclusiva devido a resultados "
                "parciais da consulta."
            )
        self.status_analise.setStyleSheet(
            "color: #765B00;" if incompletas else "color: #4A5560;"
        )
        self.status_analise.setText(status)
        self._atualizar_controles_analise()

    @staticmethod
    def _valor_csv(valor):
        if valor is None or (
            QgsVariantUtils is not None
            and QgsVariantUtils.isNull(valor)
        ):
            return ""
        if isinstance(valor, (list, tuple)):
            return " | ".join(
                GeoCARPainel._valor_csv(item) for item in valor
            )
        if isinstance(valor, dict):
            return "; ".join(
                "{}={}".format(chave, GeoCARPainel._valor_csv(item))
                for chave, item in valor.items()
            )
        return str(valor)

    def _escolher_caminho_csv(self, titulo):
        dialogo = QFileDialog(
            self,
            titulo,
            "",
            "Arquivos CSV (*.csv)",
        )
        dialogo.setAcceptMode(QFileDialog.AcceptSave)
        dialogo.setFileMode(QFileDialog.AnyFile)
        dialogo.setDefaultSuffix("csv")
        dialogo.setOption(QFileDialog.DontConfirmOverwrite, True)
        if dialogo.exec_() != QFileDialog.Accepted:
            return None
        arquivos = dialogo.selectedFiles()
        if not arquivos:
            return None
        caminho = arquivos[0]
        if not caminho.casefold().endswith(".csv"):
            caminho += ".csv"
        if os.path.exists(caminho):
            resposta = QMessageBox.question(
                self,
                "Confirmar substituição",
                "O arquivo já existe. Deseja substituí-lo?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if resposta != QMessageBox.Yes:
                return None
        return caminho

    def _escolher_caminho_pdf(self):
        dialogo = QFileDialog(
            self,
            "Exportar relatório de confrontantes",
            "",
            "Documento PDF (*.pdf)",
        )
        dialogo.setAcceptMode(QFileDialog.AcceptSave)
        dialogo.setFileMode(QFileDialog.AnyFile)
        dialogo.setDefaultSuffix("pdf")
        dialogo.setOption(QFileDialog.DontConfirmOverwrite, True)
        if dialogo.exec_() != QFileDialog.Accepted:
            return None
        arquivos = dialogo.selectedFiles()
        if not arquivos:
            return None
        caminho = arquivos[0]
        if not caminho.casefold().endswith(".pdf"):
            caminho += ".pdf"
        if os.path.exists(caminho):
            resposta = QMessageBox.question(
                self,
                "Confirmar substituição",
                "O arquivo PDF já existe. Deseja substituí-lo?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if resposta != QMessageBox.Yes:
                return None
        return caminho

    @staticmethod
    def _gravar_csv_utf8(caminho, colunas, linhas):
        with open(caminho, "w", encoding="utf-8-sig", newline="") as arquivo:
            escritor = csv.DictWriter(
                arquivo,
                fieldnames=colunas,
                delimiter=";",
                extrasaction="raise",
            )
            escritor.writeheader()
            escritor.writerows(linhas)

    def _exportar_resultados_analise_csv(self):
        resultado = self._resultado_analise_exportacao
        contexto = self._contexto_analise_exportacao
        if resultado is None or contexto is None:
            QMessageBox.information(
                self,
                "Exportação CSV",
                "Conclua uma análise CAR × SIGEF antes de exportar.",
            )
            return

        caminho = self._escolher_caminho_csv(
            "Exportar análise CAR × SIGEF"
        )
        if caminho is None:
            return

        colunas = (
            "tipo_registro",
            "identificador_car",
            "codigo_municipio_ibge",
            "municipio",
            "crs_area",
            "area_car_m2",
            "area_car_ha",
            "cobertura_confiavel",
            "cobertura_area_m2",
            "cobertura_area_ha",
            "cobertura_percentual",
            "falha_uniao",
            "diagnostico_uniao",
            "candidatas_examinadas",
            "candidatas_falharam",
            "intersecoes_area_positiva",
            "contatos_lineares",
            "contatos_pontuais",
            "candidatas_invalidas",
            "falhas_geometricas",
            "falhas_por_etapa",
            "codigo_parcela_sigef",
            "status_sigef",
            "tipo_relacao",
            "area_intersecao_m2",
            "area_intersecao_ha",
            "percentual_area_car",
            "diagnostico_fonte",
            "diagnostico_identificador",
            "diagnostico_etapa",
            "diagnostico_mensagem",
        )
        campos_resumo = {
            "identificador_car": contexto["identificador_car"],
            "codigo_municipio_ibge": contexto["codigo_municipio"],
            "municipio": contexto["municipio"],
            "crs_area": resultado.get("crs_area"),
            "area_car_m2": resultado.get("area_car_m2"),
            "area_car_ha": resultado.get("area_car_ha"),
            "cobertura_confiavel": resultado.get("cobertura_confiavel"),
            "cobertura_area_m2": resultado.get("cobertura_area_m2"),
            "cobertura_area_ha": resultado.get("cobertura_area_ha"),
            "cobertura_percentual": resultado.get(
                "cobertura_percentual"
            ),
            "falha_uniao": resultado.get("falha_uniao"),
            "diagnostico_uniao": resultado.get("falha_uniao_total"),
            "candidatas_examinadas": resultado.get(
                "candidatas_examinadas"
            ),
            "candidatas_falharam": resultado.get("candidatas_falharam"),
            "intersecoes_area_positiva": resultado.get(
                "intersecoes_area"
            ),
            "contatos_lineares": resultado.get("contatos_lineares"),
            "contatos_pontuais": resultado.get("contatos_pontuais"),
            "candidatas_invalidas": resultado.get("candidatas_invalidas"),
            "falhas_geometricas": resultado.get("falhas_geometricas"),
            "falhas_por_etapa": resultado.get("falhas_por_etapa"),
        }
        linhas = [
            dict(campos_resumo, tipo_registro="RESUMO")
        ]
        for item in resultado.get("resultados", []):
            linhas.append(
                dict(
                    campos_resumo,
                    tipo_registro="RESULTADO",
                    codigo_parcela_sigef=item.get("parcela_codigo"),
                    status_sigef=item.get("status"),
                    tipo_relacao=item.get("tipo_relacao"),
                    area_intersecao_m2=item.get("area_intersecao_m2"),
                    area_intersecao_ha=item.get("area_intersecao_ha"),
                    percentual_area_car=item.get("percentual_car"),
                )
            )
        for diagnostico in resultado.get("diagnosticos", []):
            linhas.append(
                dict(
                    campos_resumo,
                    tipo_registro="DIAGNOSTICO",
                    diagnostico_fonte=diagnostico.get("fonte"),
                    diagnostico_identificador=diagnostico.get(
                        "identificador"
                    ),
                    diagnostico_etapa=diagnostico.get("etapa"),
                    diagnostico_mensagem=diagnostico.get("mensagem"),
                )
            )
        self._salvar_exportacao_csv(caminho, colunas, linhas)

    def _campos_cadastrais_confrontante_csv(self, fonte, atributos):
        campos = (
            (
                "matricula",
                "registro_matricula",
            ),
            (
                "denominacao",
                "nome_area",
            ),
            (
                "cns",
                "registro_cns",
            ),
            (
                "codigo_imovel_rural",
                "codigo_imovel",
            ),
            (
                "municipio",
                "municipio" if fonte == "CAR" else "municipio_id",
            ),
            (
                "area_ha",
                "num_area" if fonte == "CAR" else "area_hectares",
            ),
            ("status", "ind_status" if fonte == "CAR" else "status"),
            ("situacao_informada", "situacao_informada"),
        )
        return {
            destino: atributos.get(origem)
            for destino, origem in campos
            if origem in atributos
        }

    def _exportar_resultados_confrontantes_csv(self):
        resultado = self._resultado_confrontantes_exportacao
        origem = self._contexto_confrontantes_exportacao
        if resultado is None or origem is None:
            QMessageBox.information(
                self,
                "Exportação CSV",
                "Conclua uma análise de confrontantes antes de exportar.",
            )
            return

        caminho = self._escolher_caminho_csv(
            "Exportar possíveis confrontantes"
        )
        if caminho is None:
            return

        colunas = (
            "tipo_registro",
            "fonte_origem",
            "identificador_origem",
            "municipio_origem",
            "area_origem_ha",
            "fonte_candidata",
            "identificador_candidata",
            "matricula",
            "denominacao",
            "cns",
            "codigo_imovel_rural",
            "municipio_candidata",
            "area_candidata_ha",
            "status_cadastral",
            "situacao_informada",
            "tipo_relacao",
            "distancia_minima_m",
            "extensao_limite_compartilhado_m",
            "tolerancia_m",
            "possivel_correspondencia_cadastral",
            "aviso_correspondencia",
            "candidatas_examinadas",
            "diagnostico_fonte",
            "diagnostico_identificador",
            "diagnostico_etapa",
            "diagnostico_mensagem",
        )
        atributos_origem = origem.get("atributos", {})
        fonte_origem = origem.get("fonte")
        campos_origem = self._campos_cadastrais_confrontante_csv(
            fonte_origem,
            atributos_origem,
        )
        base = {
            "fonte_origem": fonte_origem,
            "identificador_origem": origem.get("identificador"),
            "municipio_origem": campos_origem.get("municipio"),
            "area_origem_ha": campos_origem.get("area_ha"),
            "tolerancia_m": resultado.get("tolerancia_m"),
            "candidatas_examinadas": resultado.get(
                "candidatas_examinadas"
            ),
        }
        linhas = [dict(base, tipo_registro="RESUMO")]
        for item in resultado.get("resultados", []):
            atributos = item.get("atributos", {})
            dados = self._campos_cadastrais_confrontante_csv(
                item.get("fonte"),
                atributos,
            )
            linhas.append(
                dict(
                    base,
                    tipo_registro="RESULTADO",
                    fonte_candidata=item.get("fonte"),
                    identificador_candidata=item.get("identificador"),
                    matricula=dados.get("matricula"),
                    denominacao=dados.get("denominacao"),
                    cns=dados.get("cns"),
                    codigo_imovel_rural=dados.get(
                        "codigo_imovel_rural"
                    ),
                    municipio_candidata=dados.get("municipio"),
                    area_candidata_ha=dados.get("area_ha"),
                    status_cadastral=dados.get("status"),
                    situacao_informada=dados.get("situacao_informada"),
                    tipo_relacao=item.get("tipo_relacao"),
                    distancia_minima_m=item.get("distancia_m"),
                    extensao_limite_compartilhado_m=item.get(
                        "extensao_compartilhada_m"
                    ),
                    possivel_correspondencia_cadastral=item.get(
                        "possivel_correspondencia_cadastral"
                    ),
                    aviso_correspondencia=item.get(
                        "aviso_correspondencia"
                    ),
                )
            )
        for diagnostico in resultado.get("diagnosticos", []):
            linhas.append(
                dict(
                    base,
                    tipo_registro="DIAGNOSTICO",
                    diagnostico_fonte=diagnostico.get("fonte"),
                    diagnostico_identificador=diagnostico.get(
                        "identificador"
                    ),
                    diagnostico_etapa=diagnostico.get("etapa"),
                    diagnostico_mensagem=diagnostico.get("mensagem"),
                )
            )
        self._salvar_exportacao_csv(caminho, colunas, linhas)

    def _salvar_exportacao_csv(self, caminho, colunas, linhas):
        linhas_normalizadas = [
            {
                coluna: self._valor_csv(linha.get(coluna))
                for coluna in colunas
            }
            for linha in linhas
        ]
        try:
            self._gravar_csv_utf8(caminho, colunas, linhas_normalizadas)
        except (OSError, csv.Error, UnicodeError, TypeError, ValueError) as erro:
            QMessageBox.warning(
                self,
                "Falha na exportação CSV",
                "Não foi possível salvar o arquivo:\n{}".format(erro),
            )
            return
        QMessageBox.information(
            self,
            "Exportação CSV",
            "Resultados exportados para:\n{}".format(caminho),
        )

    def _exportar_relatorio_confrontantes_pdf(self):
        resultado = self._resultado_confrontantes_exportacao
        origem = self._contexto_confrontantes_exportacao
        if resultado is None or origem is None:
            QMessageBox.information(
                self,
                "Relatório PDF",
                "Conclua uma análise de confrontantes antes de exportar.",
            )
            return
        caminho = self._escolher_caminho_pdf()
        if caminho is None:
            return

        try:
            resultado_relatorio = dict(resultado)
            resultado_relatorio["municipios_ibge"] = dict(
                self._municipios_ibge
            )
            if not resultado_relatorio["municipios_ibge"]:
                try:
                    (
                        carregar_municipios_ibge,
                        listar_municipios_ibge,
                        _exibir_limite,
                        _garantir_limite,
                        _remover_limite,
                        _obter_auxiliar,
                        _codigo_auxiliar,
                        _visibilidade_auxiliar,
                    ) = _obter_funcoes_municipios_ibge()
                    dados_municipios = carregar_municipios_ibge()
                    resultado_relatorio["municipios_ibge"] = dict(
                        listar_municipios_ibge(
                            dados_municipios["camada"]
                        )
                    )
                except (
                    ImportError,
                    OSError,
                    RuntimeError,
                    TypeError,
                    ValueError,
                ) as erro_municipios:
                    print(
                        "GeoRuralSC — relatório PDF: nomes IBGE "
                        "indisponíveis; códigos não resolvidos serão "
                        "identificados como códigos. Motivo: {}"
                        .format(erro_municipios)
                    )
            itens_relatorio = []
            analisador = self._analisador_confrontantes
            if analisador is None:
                raise RuntimeError(
                    "A fonte independente da análise não está disponível."
                )
            for item in resultado.get("resultados", []):
                item_relatorio = dict(item)
                camada = (
                    analisador.camada_car
                    if item.get("fonte") == "CAR"
                    else analisador.camada_sigef
                )
                item_relatorio["_geometria_relatorio"] = None
                item_relatorio["_crs_relatorio"] = (
                    camada.crs() if camada is not None else None
                )
                item_relatorio["_erro_geometria_relatorio"] = ""
                if (
                    camada is None
                    or not camada.isValid()
                ):
                    item_relatorio["_erro_geometria_relatorio"] = (
                        "fonte independente indisponível"
                    )
                else:
                    requisicao = QgsFeatureRequest()
                    requisicao.setFilterFid(item["id_feicao"])
                    feicao = next(
                        camada.getFeatures(requisicao),
                        None,
                    )
                    if feicao is None:
                        item_relatorio["_erro_geometria_relatorio"] = (
                            "feição não encontrada na fonte independente"
                        )
                    else:
                        geometria = feicao.geometry()
                        if (
                            geometria is None
                            or geometria.isNull()
                            or geometria.isEmpty()
                        ):
                            item_relatorio[
                                "_erro_geometria_relatorio"
                            ] = "geometria candidata nula ou vazia"
                        else:
                            item_relatorio["_geometria_relatorio"] = (
                                QgsGeometry(geometria)
                            )
                itens_relatorio.append(item_relatorio)
            resultado_relatorio["resultados"] = itens_relatorio
            origem_relatorio = dict(origem)
            origem_relatorio["geometria"] = QgsGeometry(
                origem["geometria"]
            )
            origem_relatorio["crs"] = origem["crs"]
            gerar = _obter_gerador_relatorio_confrontantes_pdf()
            informacoes = gerar(
                caminho,
                resultado_relatorio,
                origem_relatorio,
                QgsProject.instance(),
            )
        except (
            ImportError,
            OSError,
            RuntimeError,
            QgsCsException,
            TypeError,
            ValueError,
        ) as erro:
            print(
                "GeoRuralSC — relatório PDF de confrontantes: "
                "falha na geração: {}".format(erro)
            )
            QMessageBox.critical(
                self,
                "Falha na geração do relatório",
                "Não foi possível gerar o relatório PDF:\n{}".format(
                    erro
                ),
            )
            return
        QMessageBox.information(
            self,
            "Relatório PDF",
            "Relatório gerado com {} página(s) e {} resultado(s):\n{}"
            .format(
                informacoes["paginas"],
                informacoes["resultados"],
                informacoes["caminho"],
            ),
        )

    def _camada_origem_confrontantes(self):
        if (
            self.seletor_fonte_confrontantes.currentData() == "SIGEF"
        ):
            return self.camada_sigef
        return self.camada_car

    def _ao_mudar_fonte_confrontantes(self, _indice):
        self._desativar_selecao_confrontantes(restaurar=True)
        self._limpar_resultados_confrontantes(limpar_origem=True)
        self.status_confrontantes.setText(
            "Selecione um imóvel CAR ou uma parcela SIGEF no mapa para "
            "iniciar."
        )
        self._atualizar_controles_confrontantes()

    def _ao_mudar_municipio_confrontantes(self, *_argumentos):
        self._desativar_selecao_confrontantes(restaurar=True)
        self._limpar_resultados_confrontantes(limpar_origem=True)
        self.status_confrontantes.setText(
            "Município alterado em CAR ou SIGEF. Selecione novamente a "
            "origem; a busca de confrontantes não será limitada ao "
            "município."
        )
        self._atualizar_controles_confrontantes()

    def _atualizar_controles_confrontantes(self):
        camada_origem = self._camada_origem_confrontantes()
        origem_disponivel = self._camada_confrontantes_disponivel(
            camada_origem
        )
        origem_valida = self._origem_confrontantes_valida()
        camadas_faltantes = self._camadas_faltantes_confrontantes()
        self.botao_selecionar_origem_confrontantes.setEnabled(
            self.iface is not None
            and origem_disponivel
            and not self._analisando_confrontantes
        )
        self.botao_carregar_camadas_confrontantes.setVisible(
            bool(camadas_faltantes)
        )
        self.botao_carregar_camadas_confrontantes.setEnabled(
            bool(camadas_faltantes)
            and not self._analisando_confrontantes
        )
        self.botao_analisar_confrontantes.setEnabled(
            origem_valida
            and not self._analisando_confrontantes
        )
        if self._analisando_confrontantes:
            return
        if not origem_disponivel:
            self.status_confrontantes.setText(
                "A camada {} não está carregada ou válida. Use "
                "“Carregar camadas necessárias” para carregá-la."
                .format(self.seletor_fonte_confrontantes.currentText())
            )
        elif not origem_valida:
            self.status_confrontantes.setText(
                "Selecione um imóvel CAR ou uma parcela SIGEF no mapa "
                "para iniciar."
            )
        elif camadas_faltantes:
            self.status_confrontantes.setText(
                "Origem válida. Para analisar, carregue: {}."
                .format(", ".join(camadas_faltantes))
            )

    @staticmethod
    def _camada_confrontantes_disponivel(camada):
        return (
            camada is not None
            and camada.isValid()
            and QgsProject.instance().mapLayer(camada.id()) is not None
        )

    def _origem_confrontantes_valida(self):
        origem = self._origem_confrontantes
        if not isinstance(origem, dict):
            return False
        camada = (
            self.camada_car
            if origem.get("fonte") == "CAR"
            else self.camada_sigef
            if origem.get("fonte") == "SIGEF"
            else None
        )
        geometria = origem.get("geometria")
        crs = origem.get("crs")
        return (
            self._camada_confrontantes_disponivel(camada)
            and geometria is not None
            and not geometria.isNull()
            and not geometria.isEmpty()
            and geometria.isGeosValid()
            and crs is not None
            and crs.isValid()
        )

    def _camadas_faltantes_confrontantes(self):
        faltantes = []
        if not self._camada_confrontantes_disponivel(self.camada_car):
            faltantes.append("a camada estadual CAR")
        if not self._camada_confrontantes_disponivel(self.camada_sigef):
            faltantes.append("as parcelas SIGEF")
        return faltantes

    def _carregar_camadas_confrontantes(self):
        faltantes = self._camadas_faltantes_confrontantes()
        if not faltantes:
            self._atualizar_controles_confrontantes()
            return
        self.status_confrontantes.setText(
            "Carregando explicitamente as camadas necessárias: {}."
            .format(", ".join(faltantes))
        )
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        if not self._camada_confrontantes_disponivel(self.camada_car):
            self._recuperar_camada_estadual()
            if not self._camada_confrontantes_disponivel(self.camada_car):
                self._carregar_imoveis_estaduais()
        if not self._camada_confrontantes_disponivel(self.camada_sigef):
            self._carregar_parcelas_sigef()
        faltantes = self._camadas_faltantes_confrontantes()
        if faltantes:
            self.status_confrontantes.setText(
                "Não foi possível carregar: {}. Verifique a aba CAR ou "
                "SIGEF para consultar a mensagem do carregador."
                .format(", ".join(faltantes))
            )
        else:
            self.status_confrontantes.setText(
                "Camadas carregadas. Selecione a origem no mapa ou "
                "execute a análise para a origem já selecionada."
            )
        self._atualizar_controles_confrontantes()

    def _alternar_detalhes_confrontante(self, expandir):
        self.painel_detalhes_confrontante.setVisible(expandir)
        self.botao_detalhes_confrontante.setText(
            "Ocultar identificação e dados cadastrais"
            if expandir
            else "Mostrar identificação e dados cadastrais"
        )

    def _alternar_detalhes_tecnicos_confrontantes(self, expandir):
        self.detalhes_tecnicos_confrontantes.setVisible(expandir)
        self.botao_detalhes_tecnicos_confrontantes.setText(
            "Ocultar detalhes técnicos"
            if expandir
            else "Mostrar detalhes técnicos"
        )

    def _alternar_selecao_confrontantes(self, ativar):
        if ativar:
            self._ativar_selecao_confrontantes()
        else:
            self._desativar_selecao_confrontantes(restaurar=True)

    def _ativar_selecao_confrontantes(self):
        camada = self._camada_origem_confrontantes()
        if (
            self.iface is None
            or camada is None
            or not camada.isValid()
            or QgsProject.instance().mapLayer(camada.id()) is None
        ):
            self._desativar_selecao_confrontantes(restaurar=False)
            self.status_confrontantes.setText(
                "Carregue a camada de origem selecionada antes de "
                "identificar uma feição."
            )
            return

        canvas = self.iface.mapCanvas()
        ferramenta_atual = canvas.mapTool()
        if ferramenta_atual in (
            self.ferramenta_identificacao,
            self.ferramenta_identificacao_sigef,
            self._ferramenta_selecao_analise,
        ):
            self._desativar_selecao_confrontantes(restaurar=False)
            self.status_confrontantes.setText(
                "Desative a ferramenta de identificação ativa na outra "
                "aba antes de selecionar a origem."
            )
            return

        ferramenta = _FerramentaSelecionarOrigemConfrontantes(
            canvas,
            camada,
            self._ao_selecionar_origem_confrontantes,
            self._erro_selecao_confrontantes,
        )
        self._ferramenta_anterior_confrontantes = ferramenta_atual
        self._ferramenta_confrontantes = ferramenta
        self._estado_confrontantes.update(
            {
                "canvas": canvas,
                "ferramenta": ferramenta,
                "ferramenta_anterior": ferramenta_atual,
                "bandas": tuple(self._destaques_confrontantes.values()),
            }
        )
        canvas.setMapTool(ferramenta)
        self.botao_selecionar_origem_confrontantes.setText(
            "Cancelar seleção da origem"
        )
        self.status_confrontantes.setText(
            "Clique em uma feição {} no mapa.".format(
                self.seletor_fonte_confrontantes.currentText()
            )
        )

    def _desativar_selecao_confrontantes(self, restaurar):
        ferramenta = self._ferramenta_confrontantes
        anterior = self._ferramenta_anterior_confrontantes
        self._ferramenta_confrontantes = None
        self._ferramenta_anterior_confrontantes = None
        self._estado_confrontantes.pop("ferramenta", None)
        self._estado_confrontantes.pop("ferramenta_anterior", None)
        self._estado_confrontantes.pop("canvas", None)
        self.botao_selecionar_origem_confrontantes.blockSignals(True)
        self.botao_selecionar_origem_confrontantes.setChecked(False)
        self.botao_selecionar_origem_confrontantes.setText(
            "Selecionar origem no mapa"
        )
        self.botao_selecionar_origem_confrontantes.blockSignals(False)
        if ferramenta is None:
            return
        ferramenta.liberar()
        if restaurar and self.iface is not None:
            canvas = self.iface.mapCanvas()
            try:
                if canvas.mapTool() is ferramenta:
                    if anterior is not None:
                        canvas.setMapTool(anterior)
                    else:
                        canvas.unsetMapTool(ferramenta)
            except (RuntimeError, TypeError) as erro:
                print(
                    "GeoCAR - SC: falha ao restaurar a ferramenta de "
                    "mapa após seleção de confrontante: {}".format(erro)
                )
        ferramenta.deleteLater()

    def _erro_selecao_confrontantes(self, mensagem):
        self.status_confrontantes.setText(
            "Não foi possível identificar a origem: {}.".format(mensagem)
        )

    def _ao_selecionar_origem_confrontantes(self, feicoes):
        if not feicoes:
            self._erro_selecao_confrontantes(
                "nenhuma feição da camada selecionada foi identificada"
            )
            return
        if len(feicoes) > 1:
            opcoes = []
            for feicao in feicoes:
                opcoes.append(
                    "Feição {} — {}".format(
                        feicao.id(),
                        self._texto_analise(
                            feicao.attribute(
                                "cod_imovel"
                                if self.seletor_fonte_confrontantes
                                .currentData()
                                == "CAR"
                                else "parcela_codigo"
                            )
                        ),
                    )
                )
            opcao, confirmado = QInputDialog.getItem(
                self,
                "Selecionar origem",
                "Mais de uma feição foi identificada. Escolha a origem:",
                opcoes,
                0,
                False,
            )
            if not confirmado:
                return
            feicao = feicoes[opcoes.index(opcao)]
        else:
            feicao = feicoes[0]

        fonte = self.seletor_fonte_confrontantes.currentData()
        camada = self._camada_origem_confrontantes()
        campo_id = "cod_imovel" if fonte == "CAR" else "parcela_codigo"
        identificador = feicao.attribute(campo_id)
        geometria = feicao.geometry()
        if geometria is None or geometria.isNull() or geometria.isEmpty():
            self._limpar_resultados_confrontantes(limpar_origem=True)
            self._erro_selecao_confrontantes(
                "a geometria da feição é nula ou vazia"
            )
            return
        if not geometria.isGeosValid():
            self._limpar_resultados_confrontantes(limpar_origem=True)
            self._erro_selecao_confrontantes(
                "a geometria selecionada é inválida e não pode ser "
                "usada como origem"
            )
            return
        atributos = {
            campo.name(): feicao.attribute(campo.name())
            for campo in camada.fields()
        }
        self._desativar_selecao_confrontantes(restaurar=True)
        self._limpar_resultados_confrontantes(limpar_origem=False)
        self._origem_confrontantes = {
            "fonte": fonte,
            "identificador": identificador,
            "id_feicao": feicao.id(),
            "geometria": QgsGeometry(geometria),
            "crs": camada.crs(),
            "atributos": atributos,
        }
        self.identificador_origem_confrontantes.setText(
            "Origem selecionada: {}".format(
                "CAR" if fonte == "CAR" else "SIGEF"
            )
        )
        self.detalhes_origem_confrontantes.setText(
            self._detalhes_origem_confrontante(
                fonte,
                identificador,
                feicao.id(),
                atributos,
            )
        )
        destaque_origem_ok = True
        try:
            self._destacar_origem_confrontante()
        except (
            QgsCsException,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            destaque_origem_ok = False
            self.status_confrontantes.setText(
                "Origem selecionada, mas o destaque falhou: {}.".format(
                    erro
                )
            )
        if destaque_origem_ok:
            self.status_confrontantes.setText(
                "Origem válida. A análise não começa automaticamente; "
                "use o botão quando estiver pronto."
            )
        self._atualizar_controles_confrontantes()

    @staticmethod
    def _formatar_medida_confrontantes(valor):
        if valor is None:
            return "—"
        return GeoCARPainel._formatar_medida_analise(
            valor,
            4,
            "m",
        )

    def _valor_tabela_confrontantes(self, item, campo):
        campo_fonte = {
            "matricula": "registro_matricula",
            "denominacao": "nome_area",
            "cns": "registro_cns",
        }[campo]
        valor = self._valor_cadastral_confrontante(
            item.get("atributos", {}),
            campo_fonte,
        )
        if valor in ("Campo ausente na fonte", "Não preenchido"):
            return "—"
        return valor

    def _identificacao_principal_confrontante(
        self,
        fonte,
        atributos,
        identificador,
    ):
        campos = {
            "CAR": {
                "matricula": "registro_matricula",
                "cns": "registro_cns",
                "nome": "nome_area",
                "codigo_rural": "codigo_imovel",
                "codigo": "cod_imovel",
            },
            "SIGEF": {
                "matricula": "registro_matricula",
                "cns": "registro_cns",
                "nome": "nome_area",
                "codigo_rural": "codigo_imovel",
                "codigo": "parcela_codigo",
            },
        }.get(fonte, {})

        matricula = self._valor_cadastral_confrontante(
            atributos,
            campos.get("matricula"),
        )
        if matricula not in ("Campo ausente na fonte", "Não preenchido"):
            cns = self._valor_cadastral_confrontante(
                atributos,
                campos.get("cns"),
            )
            texto = "Matrícula {}".format(matricula)
            if cns not in ("Campo ausente na fonte", "Não preenchido"):
                texto += " — CNS {}".format(cns)
            return texto

        nome = self._valor_cadastral_confrontante(
            atributos,
            campos.get("nome"),
        )
        if nome not in ("Campo ausente na fonte", "Não preenchido"):
            return "Denominação {}".format(nome)

        codigo_rural = self._valor_cadastral_confrontante(
            atributos,
            campos.get("codigo_rural"),
        )
        if codigo_rural not in (
            "Campo ausente na fonte",
            "Não preenchido",
        ):
            return "Código do imóvel rural {}".format(codigo_rural)

        codigo = self._valor_cadastral_confrontante(
            atributos,
            campos.get("codigo"),
        )
        if codigo not in ("Campo ausente na fonte", "Não preenchido"):
            rotulo = "Código CAR" if fonte == "CAR" else "Parcela SIGEF"
            return "{} {}".format(rotulo, codigo)
        return "Identificador {}".format(self._texto_analise(identificador))

    def _valor_cadastral_confrontante(self, atributos, campo):
        if campo is None or campo not in atributos:
            return "Campo ausente na fonte"
        valor = atributos[campo]
        if self._valor_nulo(valor) or not str(valor).strip():
            return "Não preenchido"
        return self._texto_analise(valor)

    def _detalhes_origem_confrontante(
        self,
        fonte,
        identificador,
        id_feicao,
        atributos,
    ):
        base = {
            "fonte": fonte,
            "identificador": identificador,
            "atributos": atributos,
            "tipo_relacao": "Origem da consulta",
            "distancia_m": None,
            "extensao_compartilhada_m": None,
        }
        linhas = [
            "Fonte: {}".format(fonte),
            "Identificador completo: {}".format(
                self._texto_analise(identificador)
            ),
            "Feição: {}".format(id_feicao),
            "Identificação principal: {}".format(
                self._identificacao_principal_confrontante(
                    fonte,
                    atributos,
                    identificador,
                )
            ),
        ]
        linhas.extend(
            self._detalhes_confrontante(base).splitlines()[2:]
        )
        return "\n".join(linhas)

    def _detalhes_confrontante(self, resultado):
        fonte = resultado.get("fonte", "Não informado")
        atributos = resultado.get("atributos", {})
        campos = {
            "CAR": (
                ("Matrícula", "registro_matricula"),
                ("CNS", "registro_cns"),
                ("Denominação", "nome_area"),
                ("Código do imóvel rural", "codigo_imovel"),
                ("Área (ha)", "num_area"),
                ("Município", "municipio"),
            ),
            "SIGEF": (
                ("Matrícula", "registro_matricula"),
                ("CNS", "registro_cns"),
                ("Denominação", "nome_area"),
                ("Código do imóvel rural", "codigo_imovel"),
                ("Área (ha)", "area_hectares"),
                ("Município (código IBGE)", "municipio_id"),
            ),
        }.get(fonte, ())
        linhas = [
            "Fonte: {}".format(fonte),
            "Identificador: {}".format(
                self._texto_analise(resultado.get("identificador"))
            ),
        ]
        linhas.extend(
            "{}: {}".format(
                rotulo,
                self._valor_cadastral_confrontante(atributos, campo),
            )
            for rotulo, campo in campos
        )
        campos_mostrados = {campo for _, campo in campos}
        linhas.extend(
            "{}: {}".format(
                campo,
                self._valor_cadastral_confrontante(atributos, campo),
            )
            for campo in atributos
            if campo not in campos_mostrados
        )
        linhas.append(
            "Tipo de relação: {}".format(
                resultado.get("tipo_relacao", "Não informado")
            )
        )
        linhas.append(
            "Extensão de limite compartilhado: {}".format(
                self._formatar_medida_confrontantes(
                    resultado.get("extensao_compartilhada_m")
                )
            )
        )
        linhas.append(
            "Distância mínima: {}".format(
                self._formatar_medida_confrontantes(
                    resultado.get("distancia_m")
                )
            )
        )
        aviso = resultado.get("aviso_correspondencia")
        if aviso:
            linhas.append(aviso)
        if resultado.get("tipo_relacao") == "sobreposição de área":
            area = resultado.get("area_sobreposicao_m2")
            if area is not None:
                linhas.append(
                    "Área sobreposta: {}".format(
                        self._formatar_medida_analise(
                            area,
                            4,
                            "m²",
                        )
                    )
                )
        if resultado.get("tipo_relacao") == "indeterminada":
            linhas.append(
                "Diagnóstico [{}]: {}".format(
                    resultado.get("etapa_falha") or "erro",
                    resultado.get("mensagem_falha") or "não informado",
                )
            )
        return "\n".join(linhas)

    def _limpar_destaques_confrontantes(self):
        for banda in self._destaques_confrontantes.values():
            banda.reset(QgsWkbTypes.PolygonGeometry)
            banda.hide()
        self.identificador_candidata_confrontantes.setText(
            "Resultado selecionado: nenhum"
        )
        self.detalhes_candidata_confrontantes.setText(
            "Resultado: selecione uma linha da tabela."
        )

    def _limpar_destaque_candidata_confrontante(self):
        banda = self._destaques_confrontantes.get("candidata")
        if banda is not None:
            banda.reset(QgsWkbTypes.PolygonGeometry)
            banda.hide()
        self.identificador_candidata_confrontantes.setText(
            "Resultado selecionado: nenhum"
        )
        self.detalhes_candidata_confrontantes.setText(
            "Resultado: selecione uma linha da tabela."
        )

    def _garantir_bandas_confrontantes(self):
        if self._destaques_confrontantes:
            return
        canvas = self.iface.mapCanvas()
        origem = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        origem.setColor(QColor("#886D4B"))
        origem.setFillColor(QColor(0, 0, 0, 0))
        origem.setBrushStyle(Qt.NoBrush)
        origem.setLineStyle(Qt.SolidLine)
        origem.setWidth(2)
        origem.setZValue(1000)
        candidata = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        candidata.setColor(QColor("#3D8290"))
        candidata.setFillColor(QColor(0, 0, 0, 0))
        candidata.setBrushStyle(Qt.NoBrush)
        candidata.setLineStyle(Qt.SolidLine)
        candidata.setWidth(2.5)
        candidata.setZValue(1001)
        self._destaques_confrontantes = {
            "origem": origem,
            "candidata": candidata,
        }
        self._estado_confrontantes["bandas"] = (
            origem,
            candidata,
        )

    def _destacar_origem_confrontante(self):
        origem = self._origem_confrontantes
        if origem is None or self.iface is None:
            return
        self._garantir_bandas_confrontantes()
        camada = (
            self.camada_car
            if origem["fonte"] == "CAR"
            else self.camada_sigef
        )
        banda = self._destaques_confrontantes["origem"]
        banda.setToGeometry(origem["geometria"], camada)
        banda.show()

    def _limpar_resultados_confrontantes(self, limpar_origem):
        self._resultados_confrontantes = []
        self._identificacoes_resultados_confrontantes = {}
        self._resultado_confrontantes_exportacao = None
        self._contexto_confrontantes_exportacao = None
        self.botao_exportar_confrontantes_csv.setEnabled(False)
        self.botao_exportar_confrontantes_pdf.setEnabled(False)
        self.tabela_confrontantes.blockSignals(True)
        self.tabela_confrontantes.setRowCount(0)
        self.tabela_confrontantes.blockSignals(False)
        self._limpar_destaques_confrontantes()
        self.detalhes_tecnicos_confrontantes.clear()
        self.botao_detalhes_tecnicos_confrontantes.blockSignals(True)
        self.botao_detalhes_tecnicos_confrontantes.setChecked(False)
        self.botao_detalhes_tecnicos_confrontantes.setText(
            "Mostrar detalhes técnicos"
        )
        self.botao_detalhes_tecnicos_confrontantes.blockSignals(False)
        self.detalhes_tecnicos_confrontantes.hide()
        if limpar_origem:
            self._origem_confrontantes = None
            self.identificador_origem_confrontantes.setText(
                "Origem selecionada: nenhuma"
            )
            self.identificador_candidata_confrontantes.setText(
                "Resultado selecionado: nenhum"
            )
            self.detalhes_origem_confrontantes.setText(
                "Origem: selecione uma feição no mapa."
            )
        self.botao_analisar_confrontantes.setEnabled(
            self._origem_confrontantes_valida()
            and not self._analisando_confrontantes
        )
        self._atualizar_controles_confrontantes()

    def _atualizar_progresso_confrontantes(
        self,
        etapa,
        atual,
        total,
    ):
        textos_status = {
            "indexando_car": "Construindo o índice espacial CAR…",
            "indice_car_concluido": "Índice CAR preparado.",
            "consultando_car": "Consultando candidatas CAR…",
            "consultando_sigef": "Consultando candidatas SIGEF…",
            "consulta_car_concluida": "Consulta CAR concluída.",
            "consulta_sigef_concluida": "Consulta SIGEF concluída.",
        }
        self.status_confrontantes.setText(
            textos_status.get(etapa, "Análise em andamento...")
        )
        if etapa in ("indexando_car", "indice_car_concluido"):
            self.detalhes_tecnicos_confrontantes.setText(
                "Índice espacial CAR: {} feições processadas.".format(atual)
            )
        elif etapa in ("consultando_car", "consultando_sigef"):
            self.detalhes_tecnicos_confrontantes.setText(
                "Candidatas examinadas: {}.".format(atual)
            )
        if total > 0:
            self.progresso_confrontantes.setRange(0, total)
            self.progresso_confrontantes.setValue(min(atual, total))
        else:
            self.progresso_confrontantes.setRange(0, 0)
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def _analisar_confrontantes(self):
        origem = self._origem_confrontantes
        if not self._origem_confrontantes_valida():
            self.status_confrontantes.setText(
                "Selecione um imóvel CAR ou uma parcela SIGEF no mapa "
                "para iniciar."
            )
            self._atualizar_controles_confrontantes()
            return
        camadas_faltantes = self._camadas_faltantes_confrontantes()
        if camadas_faltantes:
            self.status_confrontantes.setText(
                "Não é possível iniciar a análise: {}. Use "
                "“Carregar camadas necessárias” e tente novamente."
                .format(", ".join(camadas_faltantes))
            )
            self._atualizar_controles_confrontantes()
            return

        self._limpar_resultados_confrontantes(limpar_origem=False)
        self._analisando_confrontantes = True
        self.progresso_confrontantes.show()
        self._atualizar_controles_confrontantes()
        self.status_confrontantes.setText(
            "Iniciando consulta. O índice CAR em memória será construído "
            "se necessário e reutilizado enquanto o painel permanecer "
            "aberto."
        )
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
        try:
            if self._analisador_confrontantes is None:
                classe_analisador = (
                    _obter_classe_analisador_confrontantes()
                )
                self._analisador_confrontantes = classe_analisador(
                    self.camada_car,
                    self.camada_sigef,
                )
            resultado = self._analisador_confrontantes.analisar(
                geometria_origem=origem["geometria"],
                fonte_origem=origem["fonte"],
                identificador_origem=origem["identificador"],
                crs_origem=origem["crs"],
                tolerancia_m=self.tolerancia_confrontantes.value(),
                id_feicao_origem=origem["id_feicao"],
                atributos_origem=origem["atributos"],
                ao_progredir=self._atualizar_progresso_confrontantes,
            )
        except (
            ImportError,
            OSError,
            QgsCsException,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self._limpar_resultados_confrontantes(limpar_origem=False)
            self.status_confrontantes.setText(
                "A análise não foi concluída. Consulte os detalhes "
                "técnicos."
            )
            self.detalhes_tecnicos_confrontantes.setText(str(erro))
            self._analisando_confrontantes = False
            self.progresso_confrontantes.hide()
            self._atualizar_controles_confrontantes()
            return

        try:
            self._exibir_resultados_confrontantes(resultado)
        except (
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self.status_confrontantes.setText(
                "A análise terminou, mas os resultados não puderam ser "
                "exibidos. Consulte os detalhes técnicos."
            )
            self.detalhes_tecnicos_confrontantes.setText(str(erro))
        finally:
            self._analisando_confrontantes = False
            self.progresso_confrontantes.hide()
            self._atualizar_controles_confrontantes()

    def _exibir_resultados_confrontantes(self, resultado):
        resultados = resultado["resultados"]
        self._resultados_confrontantes = resultados
        if _identificacoes_confrontantes_pdf is None:
            _obter_gerador_relatorio_confrontantes_pdf()
        self._identificacoes_resultados_confrontantes = (
            _identificacoes_confrontantes_pdf(resultados)
            if _identificacoes_confrontantes_pdf is not None
            else {}
        )
        self._resultado_confrontantes_exportacao = resultado
        self._contexto_confrontantes_exportacao = dict(
            self._origem_confrontantes or {}
        )
        self.botao_exportar_confrontantes_csv.setEnabled(True)
        self.botao_exportar_confrontantes_pdf.setEnabled(True)
        tabela = self.tabela_confrontantes
        tabela.blockSignals(True)
        tabela.setRowCount(len(resultados))
        for linha, item in enumerate(resultados):
            chave = (
                str(item.get("fonte") or "").upper(),
                str(item.get("identificador") or "").casefold(),
                str(item.get("id_feicao") or ""),
            )
            identificacao = (
                self._identificacoes_resultados_confrontantes.get(chave)
            )
            if identificacao is None:
                raise ValueError(
                    "Não foi possível determinar o número e a cor do "
                    "possível confrontante."
                )
            identificacoes, cor_identificacao = identificacao
            valores = (
                item["fonte"],
                self._valor_tabela_confrontantes(
                    item,
                    "matricula",
                ),
                self._valor_tabela_confrontantes(
                    item,
                    "denominacao",
                ),
                self._valor_tabela_confrontantes(item, "cns"),
                identificacoes,
                item["tipo_relacao"],
                self._formatar_medida_confrontantes(
                    item["distancia_m"]
                ),
            )
            for coluna, valor in enumerate(valores):
                celula = QTableWidgetItem(str(valor))
                celula.setToolTip(str(valor))
                if coluna == 4:
                    celula.setBackground(QColor(cor_identificacao))
                    celula.setForeground(QColor("#263238"))
                tabela.setItem(linha, coluna, celula)
            tabela.setRowHeight(linha, max(30, tabela.sizeHintForRow(linha)))
        tabela.blockSignals(False)

        contagens = {}
        for item in resultados:
            tipo = item["tipo_relacao"]
            contagens[tipo] = contagens.get(tipo, 0) + 1
        resumo = "Possíveis confrontantes encontrados: {}.".format(
            len(resultados)
        )
        if contagens:
            resumo += " Relações espaciais: " + "; ".join(
                "{}: {}".format(tipo, quantidade)
                for tipo, quantidade in sorted(contagens.items())
            ) + "."
        resumo += (
            " A análise é geométrica e não comprova confrontação jurídica."
        )
        tecnicos = [
            "Candidatas examinadas: {}.".format(
                resultado["candidatas_examinadas"]
            )
        ]
        diagnosticos = resultado.get("diagnosticos", [])
        tecnicos.append(
            "Diagnósticos/falhas: {}.".format(len(diagnosticos))
        )
        for diagnostico in diagnosticos:
            tecnicos.append(
                "{} {} — {}: {}".format(
                    diagnostico.get("fonte", "fonte"),
                    diagnostico.get("identificador", ""),
                    diagnostico.get("etapa", "erro"),
                    diagnostico.get("mensagem", ""),
                )
            )
        observacoes = resultado.get("observacoes_desempenho", [])
        if observacoes:
            tecnicos.extend(observacoes)
        self.detalhes_tecnicos_confrontantes.setText("\n".join(tecnicos))
        self.status_confrontantes.setText(resumo)
        if resultados:
            tabela.setCurrentCell(0, 0)
            self._ao_selecionar_linha_confrontante(0, 0, -1, -1)

    def _ao_selecionar_linha_confrontante(
        self,
        linha,
        _coluna,
        _linha_anterior,
        _coluna_anterior,
    ):
        if (
            linha < 0
            or linha >= len(self._resultados_confrontantes)
            or self._origem_confrontantes is None
        ):
            self._limpar_destaques_confrontantes()
            return
        try:
            self._garantir_bandas_confrontantes()
            self._limpar_destaque_candidata_confrontante()
            origem = self._origem_confrontantes
            camada_origem = (
                self.camada_car
                if origem["fonte"] == "CAR"
                else self.camada_sigef
            )
            banda_origem = self._destaques_confrontantes["origem"]
            if not banda_origem.isVisible():
                self._destacar_origem_confrontante()

            item = self._resultados_confrontantes[linha]
            camada_candidata = (
                self._analisador_confrontantes.camada_car
                if item["fonte"] == "CAR"
                else self._analisador_confrontantes.camada_sigef
            )
            requisicao = QgsFeatureRequest()
            requisicao.setFilterFid(item["id_feicao"])
            feicao = next(camada_candidata.getFeatures(requisicao), None)
            if feicao is None:
                raise ValueError(
                    "A feição candidata não está disponível na fonte "
                    "de consulta."
                )
            geometria = feicao.geometry()
            if geometria is None or geometria.isNull() or geometria.isEmpty():
                raise ValueError(
                    "A geometria candidata é nula ou vazia."
                )
            chave = (
                str(item.get("fonte") or "").upper(),
                str(item.get("identificador") or "").casefold(),
                str(item.get("id_feicao") or ""),
            )
            identificacao = (
                self._identificacoes_resultados_confrontantes.get(chave)
            )
            if identificacao is None:
                raise ValueError(
                    "A identificação visual do resultado selecionado "
                    "não está disponível."
                )
            banda_candidata = self._destaques_confrontantes["candidata"]
            banda_candidata.setColor(QColor(identificacao[1]))
            banda_candidata.setToGeometry(
                geometria,
                camada_candidata,
            )
            banda_candidata.show()
            self.identificador_candidata_confrontantes.setText(
                "Resultado {} — {}".format(
                    identificacao[0],
                    item["fonte"],
                )
            )
            self.detalhes_candidata_confrontantes.setText(
                self._detalhes_confrontante(item)
            )
            self._enquadrar_destaques_confrontantes(
                origem["geometria"],
                camada_origem,
                geometria,
                camada_candidata,
            )
        except (
            QgsCsException,
            RuntimeError,
            TypeError,
            ValueError,
        ) as erro:
            self._limpar_destaque_candidata_confrontante()
            self.status_confrontantes.setText(
                "Linha selecionada, mas o destaque falhou: {}.".format(
                    erro
                )
            )

    def _enquadrar_destaques_confrontantes(
        self,
        geometria_origem,
        camada_origem,
        geometria_candidata,
        camada_candidata,
    ):
        canvas = self.iface.mapCanvas()
        crs_destino = canvas.mapSettings().destinationCrs()
        projeto = QgsProject.instance()
        geometrias = []
        for geometria, camada in (
            (geometria_origem, camada_origem),
            (geometria_candidata, camada_candidata),
        ):
            transformada = QgsGeometry(geometria)
            transformacao = QgsCoordinateTransform(
                camada.crs(),
                crs_destino,
                projeto,
            )
            transformada.transform(transformacao)
            geometrias.append(transformada)

        extensao_origem = geometrias[0].boundingBox()
        extensao_candidata = geometrias[1].boundingBox()
        extensao_visivel = canvas.extent()
        if (
            extensao_visivel.contains(extensao_origem)
            and extensao_visivel.contains(extensao_candidata)
        ):
            return

        enquadramento = QgsRectangle(extensao_origem)
        enquadramento.combineExtentWith(extensao_candidata)
        largura = max(
            enquadramento.width(),
            extensao_visivel.width() * 0.08,
        ) * 1.25
        altura = max(
            enquadramento.height(),
            extensao_visivel.height() * 0.08,
        ) * 1.25
        centro_x = enquadramento.center().x()
        centro_y = enquadramento.center().y()
        canvas.setExtent(
            QgsRectangle(
                centro_x - largura / 2,
                centro_y - altura / 2,
                centro_x + largura / 2,
                centro_y + altura / 2,
            )
        )
        canvas.refresh()

    def _aplicar_filtro_sigef(self):
        camada = self.camada_sigef
        codigo = self.seletor_municipio_sigef.currentData()
        if camada is None or codigo is None:
            self.status_sigef.setText(
                "Carregue a camada e selecione um município da lista."
            )
            self.status_sigef.setStyleSheet("color: #765B00;")
            return
        municipios = dict(self._municipios_ibge)
        nome_municipio = municipios.get(str(codigo))
        if nome_municipio is None:
            self.status_sigef.setText(
                "O município selecionado não pertence à lista IBGE "
                "validada. Nenhum filtro foi alterado."
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        self._ativar_visualizacao_sigef()
        subset_anterior = camada.subsetString()
        codigo_anterior = camada.customProperty(
            "geocar/sigef/cd_mun",
            None,
        )
        try:
            (
                aplicar_filtro_municipal,
                _limpar,
                _listar,
                _resumir,
                _subset,
                _validar,
            ) = _obter_funcoes_filtro_sigef()
            resumo = aplicar_filtro_municipal(
                camada,
                str(codigo),
                self._subset_sigef_original,
            )
            (
                _carregar,
                _listar_municipios,
                exibir_limite_municipal,
                _garantir_limite,
                _remover,
                _obter_auxiliar,
                _codigo_auxiliar,
                _visibilidade_auxiliar,
            ) = _obter_funcoes_municipios_ibge()
            auxiliar_preexistente = _obter_auxiliar()
            if self._visibilidade_limite_sigef_antes is None:
                self._visibilidade_limite_sigef_antes = (
                    _visibilidade_auxiliar(auxiliar_preexistente)
                    if auxiliar_preexistente is not None
                    else False
                )
            self._camada_limite_sigef = exibir_limite_municipal(
                self.camada_municipios_ibge,
                str(codigo),
                nome_municipio,
                camada_referencia=camada,
            )
        except (ImportError, RuntimeError, TypeError, ValueError) as erro:
            falhas_restauracao = []
            try:
                if not camada.setSubsetString(subset_anterior):
                    falhas_restauracao.append(
                        "o subset SIGEF anterior não pôde ser restaurado"
                    )
                if codigo_anterior is None:
                    camada.removeCustomProperty(
                        "geocar/sigef/cd_mun"
                    )
                else:
                    camada.setCustomProperty(
                        "geocar/sigef/cd_mun",
                        str(codigo_anterior),
                    )
                camada.triggerRepaint()
            except (RuntimeError, TypeError, ValueError) as erro_restauracao:
                falhas_restauracao.append(
                    "falha ao restaurar o subset SIGEF: {}".format(
                        erro_restauracao
                    )
                )
            detalhe_restauracao = (
                " " + "; ".join(falhas_restauracao) + "."
                if falhas_restauracao
                else " O subset anterior foi restaurado."
            )
            self.status_sigef.setText(
                "Não foi possível aplicar conjuntamente o filtro SIGEF "
                "e o limite IBGE: {}.{}".format(
                    erro,
                    detalhe_restauracao,
                )
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        if self.ferramenta_identificacao_sigef is not None:
            self.ferramenta_identificacao_sigef.limpar_destaque()
        self._definir_ficha_sigef(
            "Filtro aplicado. Ative a identificação e clique em uma "
            "parcela SIGEF."
        )
        texto = self._formatar_resumo_sigef(
            "Município: {} (CD_MUN {}).".format(nome_municipio, codigo),
            resumo,
        )
        texto += self._atualizar_simbologia_sigef()
        self._ajustar_zoom_sigef(texto)

    def _limpar_filtro_sigef(self):
        camada = self.camada_sigef
        if camada is None:
            return
        try:
            (
                _aplicar,
                limpar_filtro_municipal,
                _listar,
                _resumir,
                _subset,
                _validar,
            ) = _obter_funcoes_filtro_sigef()
            resumo = limpar_filtro_municipal(
                camada,
                self._subset_sigef_original,
            )
            _, _, _, _, remover_limite_auxiliar, _, _, _ = (
                _obter_funcoes_municipios_ibge()
            )
            remover_limite_auxiliar()
            self._camada_limite_sigef = None
            self._visibilidade_limite_sigef_antes = None
        except (ImportError, RuntimeError, TypeError, ValueError) as erro:
            self.status_sigef.setText(
                "Não foi possível limpar o filtro municipal SIGEF: "
                "{}.".format(erro)
            )
            self.status_sigef.setStyleSheet("color: #8B1E1E;")
            return

        self.seletor_municipio_sigef.blockSignals(True)
        self.seletor_municipio_sigef.setCurrentIndex(0)
        self.seletor_municipio_sigef.blockSignals(False)
        if self.ferramenta_identificacao_sigef is not None:
            self._desativar_consulta_sigef(restaurar=True)
        self._definir_ficha_sigef(
            "Filtro removido. A camada voltou ao subset preexistente."
        )
        texto = self._formatar_resumo_sigef(
            "Filtro municipal removido; limite auxiliar removido.",
            resumo,
        )
        texto += self._atualizar_simbologia_sigef()
        self.status_sigef.setStyleSheet("color: #4A5560;")
        self.status_sigef.setText(texto)

    @staticmethod
    def _formatar_resumo_sigef(prefixo, resumo):
        quantidade = resumo.get("quantidade")
        status = resumo.get("status", {})
        linhas = [prefixo]
        if quantidade is None:
            linhas.append("Quantidade de parcelas: indisponível.")
        else:
            linhas.append(
                "Quantidade de parcelas: {}.".format(quantidade)
            )
        if status:
            linhas.append(
                "Distribuição por status: "
                + "; ".join(
                    "{}: {}".format(nome, total)
                    for nome, total in status.items()
                )
                + "."
            )
        else:
            linhas.append("Nenhuma parcela encontrada no filtro.")
        return "\n".join(linhas)

    def _ajustar_zoom_sigef(self, texto_status):
        try:
            if self._camada_limite_sigef is None:
                raise ValueError(
                    "A geometria do limite municipal não está disponível."
                )
            projeto = QgsProject.instance()
            transformacao = QgsCoordinateTransform(
                self._camada_limite_sigef.crs(),
                projeto.crs(),
                projeto.transformContext(),
            )
            extensao = transformacao.transformBoundingBox(
                self._camada_limite_sigef.extent()
            )
            if extensao.isEmpty():
                raise ValueError("A extensão filtrada está vazia.")
            extensao.scale(1.05)
            canvas = self.iface.mapCanvas()
            canvas.setExtent(extensao)
            canvas.refresh()
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            self.status_sigef.setStyleSheet("color: #765B00;")
            self.status_sigef.setText(
                texto_status
                + "\nO filtro foi aplicado, mas o zoom não pôde ser "
                "ajustado: {}.".format(erro)
            )
            return

        self.status_sigef.setStyleSheet("color: #4A5560;")
        self.status_sigef.setText(texto_status)
        self._definir_ficha_sigef(
            "Filtro aplicado. Ative a identificação e clique em uma "
            "parcela SIGEF."
        )

    def _alternar_consulta_sigef(self, ativar):
        if self._alterando_botao_consulta_sigef:
            return
        if ativar:
            self._ativar_consulta_sigef()
        else:
            self._desativar_consulta_sigef(restaurar=True)

    def _definir_botao_consulta_sigef(self, ativo):
        self._alterando_botao_consulta_sigef = True
        self.botao_consultar_sigef.setChecked(ativo)
        self.botao_consultar_sigef.setText(
            "Desativar identificação SIGEF"
            if ativo
            else "Identificar parcela no mapa"
        )
        self._alterando_botao_consulta_sigef = False

    def _ativar_consulta_sigef(self):
        camada = self.camada_sigef
        try:
            disponivel = (
                camada is not None
                and camada.isValid()
                and QgsProject.instance().mapLayer(camada.id()) is not None
            )
        except (RuntimeError, TypeError):
            disponivel = False
        if not disponivel:
            self._definir_botao_consulta_sigef(False)
            self.botao_consultar_sigef.setEnabled(False)
            self._mostrar_erro(
                "Carregue uma camada SIGEF válida antes de iniciar a "
                "identificação."
            )
            return

        self._ativar_visualizacao_sigef()
        if self.ferramenta_identificacao is not None:
            self._desativar_consulta(restaurar=True)
        if self.ferramenta_identificacao_sigef is not None:
            canvas = self.iface.mapCanvas()
            if canvas.mapTool() is self.ferramenta_identificacao_sigef:
                self._definir_botao_consulta_sigef(True)
                return
            self._desativar_consulta_sigef(restaurar=False)

        canvas = self.iface.mapCanvas()
        try:
            classe_identificacao = _obter_classe_identificacao_sigef()
            ferramenta_anterior = canvas.mapTool()
            ferramenta = classe_identificacao(
                canvas,
                camada,
                self._ao_identificar_feicoes_sigef,
                self._erro_identificacao_sigef,
                self._consulta_sigef_desativada,
            )
            self.ferramenta_identificacao_sigef = ferramenta
            self.ferramenta_anterior_sigef = ferramenta_anterior
            self._estado_ferramenta_sigef.update(
                {
                    "canvas": canvas,
                    "ferramenta": ferramenta,
                    "ferramenta_anterior": ferramenta_anterior,
                }
            )
            canvas.setMapTool(ferramenta)
        except (ImportError, OSError, RuntimeError, TypeError) as erro:
            self.ferramenta_identificacao_sigef = None
            self.ferramenta_anterior_sigef = None
            self._estado_ferramenta_sigef.clear()
            self._definir_botao_consulta_sigef(False)
            self._mostrar_erro(
                "Não foi possível ativar a identificação SIGEF: {}.".format(
                    erro
                )
            )
            return

        self._definir_botao_consulta_sigef(True)
        self._definir_ficha_sigef(
            "Identificação ativa. Clique em uma parcela SIGEF no mapa."
        )

    def _desativar_consulta_sigef(self, restaurar):
        ferramenta = self.ferramenta_identificacao_sigef
        anterior = self.ferramenta_anterior_sigef
        self.ferramenta_identificacao_sigef = None
        self.ferramenta_anterior_sigef = None
        self._estado_ferramenta_sigef.clear()
        self._definir_botao_consulta_sigef(False)

        if ferramenta is not None:
            ferramenta.liberar()
            if restaurar and self.iface is not None:
                canvas = self.iface.mapCanvas()
                self._desativando_consulta_sigef = True
                try:
                    if canvas.mapTool() is ferramenta:
                        if anterior is not None:
                            canvas.setMapTool(anterior)
                        else:
                            canvas.unsetMapTool(ferramenta)
                except (RuntimeError, TypeError) as erro:
                    print(
                        "GeoCAR - SC: não foi possível restaurar a "
                        "ferramenta anterior ao SIGEF: {}".format(erro)
                    )
                    try:
                        canvas.unsetMapTool(ferramenta)
                    except (RuntimeError, TypeError):
                        pass
                finally:
                    self._desativando_consulta_sigef = False
            ferramenta.deleteLater()

        self._limpar_ficha_sigef()

    def _consulta_sigef_desativada(self):
        if self._desativando_consulta_sigef:
            return
        ferramenta = self.ferramenta_identificacao_sigef
        self.ferramenta_identificacao_sigef = None
        self.ferramenta_anterior_sigef = None
        self._estado_ferramenta_sigef.clear()
        self._definir_botao_consulta_sigef(False)
        self._limpar_ficha_sigef()
        if ferramenta is not None:
            ferramenta.liberar()
            ferramenta.deleteLater()

    def _erro_identificacao_sigef(self, mensagem):
        self._definir_ficha_sigef(mensagem)
        if "não está mais disponível" in mensagem:
            self._desativar_consulta_sigef(restaurar=True)
            self.botao_consultar_sigef.setEnabled(False)
        self.status_sigef.setText(mensagem)
        self.status_sigef.setStyleSheet("color: #8B1E1E;")

    def _ao_identificar_feicoes_sigef(self, feicoes):
        if not feicoes:
            self._definir_ficha_sigef(
                "Nenhuma parcela SIGEF identificada neste ponto."
            )
            return
        if len(feicoes) > 1:
            opcoes = []
            for feicao in feicoes:
                campos = self.camada_sigef.fields()
                indice = campos.indexFromName("parcela_codigo")
                codigo = (
                    feicao.attribute(indice)
                    if indice != -1
                    else None
                )
                opcoes.append(
                    "Feição {} — {}".format(
                        feicao.id(),
                        codigo
                        if not self._valor_nulo(codigo)
                        and str(codigo).strip()
                        else "Código não informado",
                    )
                )
            opcao, confirmado = QInputDialog.getItem(
                self,
                "Parcelas SIGEF sobrepostas",
                "Há múltiplas parcelas neste local. Escolha um registro:",
                opcoes,
                0,
                False,
            )
            if not confirmado:
                self._definir_ficha_sigef(
                    "Seleção de parcela cancelada."
                )
                return
            feicao = feicoes[opcoes.index(opcao)]
        else:
            feicao = feicoes[0]

        campos_exibidos = (
            "parcela_codigo",
            "status",
            "area_hectares",
            "municipio_id",
            "registro_cns",
            "registro_matricula",
            "natureza",
            "codigo_imovel",
            "uf_id",
        )
        campos = self.camada_sigef.fields()
        for nome in campos_exibidos:
            indice = campos.indexFromName(nome)
            valor = feicao.attribute(indice) if indice != -1 else None
            texto = self._formatar_atributo_sigef(nome, valor, indice != -1)
            self.valores_ficha_sigef[nome].setText(texto)
        self.mensagem_ficha_sigef.setText("Parcela SIGEF identificada.")
        if self.ferramenta_identificacao_sigef is not None:
            self.ferramenta_identificacao_sigef.destacar_feicao(feicao)

    def _formatar_atributo_sigef(self, nome, valor, campo_presente):
        if not campo_presente:
            return "Campo ausente"
        if self._valor_nulo(valor) or (
            isinstance(valor, str) and not valor.strip()
        ):
            return "Não informado"
        if nome == "area_hectares":
            if isinstance(valor, bool):
                return "Valor inválido"
            try:
                area = float(valor)
            except (TypeError, ValueError, OverflowError):
                return "Valor inválido"
            if not math.isfinite(area):
                return "Valor inválido"
            return "{:,.4f} ha".format(area).replace(
                ",",
                "X",
            ).replace(".", ",").replace("X", ".")
        return str(valor).strip()

    def _definir_ficha_sigef(self, mensagem):
        self.mensagem_ficha_sigef.setText(mensagem)
        for widget in self.valores_ficha_sigef.values():
            widget.setText("Não informado")

    def _limpar_ficha_sigef(self):
        self._definir_ficha_sigef(
            "Ative a identificação e clique em uma parcela SIGEF."
        )

    def _copiar_sha256_registrado(self):
        sha256 = self.valor_sha256.text()
        if sha256 and sha256 != "Não registrado":
            QApplication.clipboard().setText(sha256)

    def _iniciar_verificacao_atualizacoes(self):
        thread = self._thread_verificacao_atualizacao
        if thread is not None and thread.isRunning():
            return

        thread = _ThreadVerificacaoAtualizacao(QApplication.instance())
        thread.resultado_pronto.connect(
            self._ao_receber_resultado_verificacao
        )
        thread.finished.connect(
            self._ao_finalizar_thread_verificacao
        )
        thread.finished.connect(thread.deleteLater)
        self._thread_verificacao_atualizacao = thread
        self.botao_verificar_atualizacoes.setEnabled(False)
        self._definir_resultado_verificacao(
            "Consultando SICAR...",
            "info",
        )
        thread.start()

    def _ao_receber_resultado_verificacao(self, resultado):
        estados = {
            "mais_recente": (
                "Data mais recente no portal",
                "warning",
            ),
            "mesma_data": (
                "Mesma data; isso não confirma a atualização do arquivo",
                "info",
            ),
            "data_local_desconhecida": (
                "Data local desconhecida",
                "warning",
            ),
            "erro": (
                "Erro na verificação",
                "error",
            ),
        }
        if not isinstance(resultado, dict):
            resultado = {
                "estado": "erro",
                "mensagem": "O módulo de verificação retornou um resultado inválido.",
            }
        estado = resultado.get("estado")
        titulo, estilo = estados.get(
            estado,
            ("Erro na verificação", "error"),
        )
        mensagem = resultado.get("mensagem")
        if not isinstance(mensagem, str) or not mensagem.strip():
            mensagem = "O módulo de verificação retornou um resultado inválido."
            titulo, estilo = "Erro na verificação", "error"
        self._definir_resultado_verificacao(
            "{}: {}".format(titulo, mensagem),
            estilo,
        )

    def _ao_finalizar_thread_verificacao(self):
        self._thread_verificacao_atualizacao = None
        self.botao_verificar_atualizacoes.setEnabled(True)

    def _definir_resultado_verificacao(self, mensagem, estilo):
        cores = {
            "info": "#4A5560",
            "warning": "#765B00",
            "error": "#8B1E1E",
        }
        cor = cores.get(estilo, cores["info"])
        self.resultado_verificacao_atualizacao.setStyleSheet(
            "color: {};".format(cor)
        )
        self.resultado_verificacao_atualizacao.setText(mensagem)

    def _iniciar_verificacao_integridade(self):
        thread = self._thread_verificacao_integridade
        if thread is not None and thread.isRunning():
            return

        thread = _ThreadVerificacaoIntegridade(QApplication.instance())
        thread.resultado_pronto.connect(
            self._ao_receber_resultado_integridade
        )
        thread.finished.connect(
            self._ao_finalizar_thread_integridade
        )
        thread.finished.connect(thread.deleteLater)
        self._thread_verificacao_integridade = thread
        self.botao_verificar_integridade.setEnabled(False)
        self._definir_resultado_integridade(
            "Verificando integridade...",
            "info",
        )
        thread.start()

    def _ao_receber_resultado_integridade(self, resultado):
        estados = {
            "integro": ("Referência local coincidente", "info"),
            "divergente": ("Referência local diferente", "warning"),
            "inconclusivo": ("Verificação inconclusiva", "warning"),
            "arquivo_ausente": ("Arquivo ausente", "error"),
            "referencia_ausente": ("Referência ausente", "error"),
            "erro": ("Erro na verificação", "error"),
        }
        if not isinstance(resultado, dict):
            resultado = {
                "estado": "erro",
                "mensagem": (
                    "O módulo de integridade retornou um resultado inválido."
                ),
            }

        estado = resultado.get("estado")
        titulo, estilo = estados.get(
            estado,
            ("Erro na verificação", "error"),
        )
        mensagem = resultado.get("mensagem")
        if not isinstance(mensagem, str) or not mensagem.strip():
            mensagem = (
                "O módulo de integridade retornou um resultado inválido."
            )
            titulo, estilo = "Erro na verificação", "error"

        detalhes = [
            "{}: {}".format(titulo, mensagem),
        ]
        caminho = resultado.get("caminho_arquivo")
        if caminho:
            detalhes.append("Arquivo: {}".format(caminho))
        tamanhos = (
            ("Tamanho registrado", "tamanho_registrado_bytes"),
            ("Tamanho calculado", "tamanho_calculado_bytes"),
        )
        for rotulo, campo in tamanhos:
            valor = resultado.get(campo)
            if valor is not None:
                detalhes.append("{}: {} bytes".format(rotulo, valor))
        hashes = (
            ("SHA-256 registrado", "sha256_registrado"),
            ("SHA-256 calculado", "sha256_calculado"),
        )
        for rotulo, campo in hashes:
            valor = resultado.get(campo)
            if valor:
                detalhes.append("{}: {}".format(rotulo, valor))

        self._definir_resultado_integridade(
            "\n".join(detalhes),
            estilo,
        )

    def _ao_finalizar_thread_integridade(self):
        self._thread_verificacao_integridade = None
        self.botao_verificar_integridade.setEnabled(True)

    def _definir_resultado_integridade(self, mensagem, estilo):
        cores = {
            "info": "#4A5560",
            "warning": "#765B00",
            "error": "#8B1E1E",
        }
        cor = cores.get(estilo, cores["info"])
        self.resultado_verificacao_integridade.setStyleSheet(
            "color: {};".format(cor)
        )
        self.resultado_verificacao_integridade.setText(mensagem)

    def _abrir_portal_oficial(self):
        url = QUrl("https://consulta.car.gov.br/geoservices")
        if not QDesktopServices.openUrl(url):
            self._mostrar_erro(
                "Não foi possível abrir o portal oficial do SICAR."
            )

    @staticmethod
    def _criar_secao(titulo):
        secao = QFrame()
        secao.setObjectName("secaoGeoCAR")
        layout = QVBoxLayout(secao)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        rotulo = QLabel(titulo)
        rotulo.setObjectName("tituloSecaoGeoCAR")
        layout.addWidget(rotulo)
        return secao, layout

    def _criar_secao_municipio(self):
        secao, layout = self._criar_secao("Município")
        self.seletor_municipio = QComboBox()
        try:
            municipios = _obter_municipios_estaduais()
        except (OSError, RuntimeError, ValueError) as erro:
            self.seletor_municipio.setEnabled(False)
            self._mostrar_erro(
                "Não foi possível carregar a lista de municípios: {}".format(
                    erro
                )
            )
        else:
            self.seletor_municipio.addItems(municipios)
            self.seletor_municipio.setEnabled(bool(municipios))
            self.seletor_municipio.currentTextChanged.connect(
                self._ao_selecionar_municipio
            )
            if not municipios:
                self._mostrar_erro(
                    "Nenhum município preenchido foi encontrado no campo "
                    "'municipio' do GeoPackage estadual."
                )

        layout.addWidget(self.seletor_municipio)
        aviso = QLabel(
            "Após carregar, a seleção filtra mapa e indicadores."
        )
        aviso.setWordWrap(True)
        aviso.setStyleSheet("color: #666666; font-size: 9px;")
        layout.addWidget(aviso)
        return secao

    def _criar_secao_arquivo(self):
        secao, layout = self._criar_secao("Arquivo do CAR")
        self.campo_arquivo = QLineEdit("Nenhum arquivo selecionado")
        self.campo_arquivo.setReadOnly(True)
        botao_selecionar = QPushButton("Selecionar arquivo")
        botao_selecionar.setEnabled(False)
        botao_carregar = QPushButton("Carregar imóveis estaduais")
        botao_carregar.clicked.connect(self._carregar_imoveis_estaduais)
        layout.addWidget(self.campo_arquivo)
        layout.addWidget(botao_selecionar)
        layout.addWidget(botao_carregar)
        layout.addWidget(self._criar_secao_consulta())
        return secao

    def _criar_secao_consulta(self):
        self.botao_consultar = QPushButton("Consultar imóvel no mapa")
        self.botao_consultar.setCheckable(True)
        self.botao_consultar.setEnabled(False)
        self.botao_consultar.toggled.connect(self._alternar_consulta)
        return self.botao_consultar

    def _criar_secao_resumo(self):
        secao, layout = self._criar_secao("Resumo cadastral")
        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(10)

        indicadores = (
            "Imóveis cadastrados",
            "Registros ativos",
            "Registros pendentes",
            "Aguardando análise",
        )
        self.valores_indicadores = {}
        for indice, nome in enumerate(indicadores):
            linha, coluna = divmod(indice, 2)
            cartao = QWidget()
            cartao_layout = QVBoxLayout(cartao)
            cartao_layout.setContentsMargins(4, 4, 4, 4)
            rotulo = QLabel(nome)
            rotulo.setWordWrap(True)
            valor = QLabel("—")
            cartao_layout.addWidget(rotulo)
            cartao_layout.addWidget(valor)
            grade.addWidget(cartao, linha, coluna)
            self.valores_indicadores[nome] = valor

        layout.addLayout(grade)
        return secao

    def _criar_secao_ficha(self):
        secao, layout = self._criar_secao(
            "Informações do imóvel selecionado"
        )
        self.mensagem_ficha = QLabel(
            "Clique em Consultar imóvel no mapa e selecione um polígono."
        )
        self.mensagem_ficha.setWordWrap(True)
        layout.addWidget(self.mensagem_ficha)

        self.valores_ficha = {}
        campos = (
            ("Município", "municipio"),
            ("Código CAR", "cod_imovel"),
            ("Área declarada (ha)", "num_area"),
            ("Situação cadastral", "ind_status"),
            ("Condição de análise", "des_condic"),
            ("Data de atualização", "dat_atuali"),
        )
        for rotulo, campo in campos:
            linha = QHBoxLayout()
            nome = QLabel(rotulo + ":")
            nome.setMinimumWidth(132)
            valor = (
                QLineEdit()
                if campo == "cod_imovel"
                else QLabel("Não informado")
            )
            if campo == "cod_imovel":
                valor.setReadOnly(True)
                valor.setClearButtonEnabled(False)
                valor.setMinimumWidth(0)
                valor.setSizePolicy(
                    QSizePolicy.Expanding,
                    QSizePolicy.Fixed,
                )
            elif isinstance(valor, QLabel):
                valor.setWordWrap(True)
                valor.setTextInteractionFlags(
                    Qt.TextSelectableByMouse
                )
            linha.addWidget(nome)
            linha.addWidget(valor, 1)

            if campo == "cod_imovel":
                self.botao_copiar_codigo = QPushButton("Copiar")
                self.botao_copiar_codigo.setEnabled(False)
                self.botao_copiar_codigo.clicked.connect(
                    self._copiar_codigo_car
                )
                linha.addWidget(self.botao_copiar_codigo)

            layout.addLayout(linha)
            self.valores_ficha[campo] = valor
        return secao

    def _alternar_consulta(self, ativar):
        if self._alterando_botao_consulta:
            return
        if ativar:
            self._ativar_consulta()
        else:
            self._desativar_consulta(restaurar=True)

    def _definir_botao_consulta(self, ativo):
        self._alterando_botao_consulta = True
        self.botao_consultar.setChecked(ativo)
        self.botao_consultar.setText(
            "Desativar consulta no mapa"
            if ativo
            else "Consultar imóvel no mapa"
        )
        self._alterando_botao_consulta = False

    def _ativar_consulta(self):
        if self.ferramenta_identificacao is not None:
            canvas = self.iface.mapCanvas()
            if canvas.mapTool() is self.ferramenta_identificacao:
                self._definir_botao_consulta(True)
                return
            self._desativar_consulta(restaurar=False)

        camada = self.camada_car
        try:
            camada_disponivel = (
                camada is not None
                and camada.isValid()
                and QgsProject.instance().mapLayer(camada.id()) is not None
            )
        except (RuntimeError, TypeError):
            camada_disponivel = False

        if not camada_disponivel:
            self._definir_botao_consulta(False)
            self.botao_consultar.setEnabled(False)
            self._mostrar_erro(
                "Carregue uma camada CAR válida antes de iniciar a consulta."
            )
            return

        canvas = self.iface.mapCanvas()
        try:
            classe_identificacao = _obter_classe_identificacao()
            ferramenta_anterior = canvas.mapTool()
            ferramenta = classe_identificacao(
                canvas,
                camada,
                self._ao_identificar_feicoes,
                self._erro_identificacao,
                self._consulta_desativada,
            )
            self.ferramenta_identificacao = ferramenta
            self.ferramenta_anterior = ferramenta_anterior
            self._estado_ferramenta.update(
                {
                    "canvas": canvas,
                    "ferramenta": ferramenta,
                    "ferramenta_anterior": ferramenta_anterior,
                }
            )
            canvas.setMapTool(ferramenta)
        except (ImportError, OSError, RuntimeError, TypeError) as erro:
            self.ferramenta_identificacao = None
            self.ferramenta_anterior = None
            self._estado_ferramenta.clear()
            self._definir_botao_consulta(False)
            self._mostrar_erro(
                "Não foi possível ativar a consulta no mapa: {}".format(
                    erro
                )
            )
            return

        self._definir_botao_consulta(True)
        self.mensagem_ficha.setText(
            "Consulta ativa. Clique em um polígono da camada CAR."
        )

    def _desativar_consulta(self, restaurar):
        ferramenta = self.ferramenta_identificacao
        anterior = self.ferramenta_anterior
        self.ferramenta_identificacao = None
        self.ferramenta_anterior = None
        self._estado_ferramenta.clear()
        self._definir_botao_consulta(False)

        if ferramenta is not None:
            ferramenta.liberar()
            if restaurar and self.iface is not None:
                canvas = self.iface.mapCanvas()
                self._desativando_consulta = True
                try:
                    if canvas.mapTool() is ferramenta:
                        if anterior is not None:
                            canvas.setMapTool(anterior)
                        else:
                            canvas.unsetMapTool(ferramenta)
                except (RuntimeError, TypeError) as erro:
                    print(
                        "GeoCAR - SC: não foi possível restaurar a "
                        "ferramenta anterior: {}".format(erro)
                    )
                    try:
                        canvas.unsetMapTool(ferramenta)
                    except (RuntimeError, TypeError):
                        pass
                finally:
                    self._desativando_consulta = False
            ferramenta.deleteLater()

        self._limpar_ficha()

    def _consulta_desativada(self):
        if self._desativando_consulta:
            return
        ferramenta = self.ferramenta_identificacao
        self.ferramenta_identificacao = None
        self.ferramenta_anterior = None
        self._estado_ferramenta.clear()
        self._definir_botao_consulta(False)
        self._limpar_ficha()
        if ferramenta is not None:
            ferramenta.liberar()
            ferramenta.deleteLater()

    def _erro_identificacao(self, mensagem):
        self._limpar_ficha(mensagem)
        if "não está mais disponível" in mensagem:
            self._desativar_consulta(restaurar=True)
            self.botao_consultar.setEnabled(False)
        self._mostrar_erro(mensagem)

    def _ao_identificar_feicoes(self, feicoes):
        feicoes_unicas = {}
        for feicao in feicoes:
            feicoes_unicas[feicao.id()] = feicao
        feicoes = list(feicoes_unicas.values())

        if not feicoes:
            self._limpar_ficha("Nenhum imóvel CAR identificado neste ponto.")
            return

        if len(feicoes) > 1:
            opcoes = []
            for feicao in feicoes:
                indice = self.camada_car.fields().indexFromName(
                    "cod_imovel"
                )
                codigo = (
                    feicao.attribute(indice)
                    if indice != -1
                    else None
                )
                codigo = (
                    str(codigo)
                    if not self._valor_nulo(codigo)
                    and str(codigo).strip()
                    else "Código CAR não informado"
                )
                opcoes.append(
                    "Feição {} — {}".format(feicao.id(), codigo)
                )

            opcao, confirmado = QInputDialog.getItem(
                self,
                "Imóveis sobrepostos",
                "Há múltiplos imóveis neste local. Escolha um registro:",
                opcoes,
                0,
                False,
            )
            if not confirmado:
                self._limpar_ficha("Seleção de imóvel cancelada.")
                return
            feicao = feicoes[opcoes.index(opcao)]
        else:
            feicao = feicoes[0]

        self._mostrar_ficha(feicao)
        if self.ferramenta_identificacao is not None:
            self.ferramenta_identificacao.destacar_feicao(feicao)

    def _mostrar_ficha(self, feicao):
        campos = self.camada_car.fields()
        for nome, widget in self.valores_ficha.items():
            indice = campos.indexFromName(nome)
            if indice == -1:
                texto = "Campo ausente"
            else:
                valor = feicao.attribute(indice)
                texto = self._formatar_atributo(nome, valor)
            if nome == "cod_imovel":
                widget.setText(texto)
                self._codigo_car_copiavel = (
                    texto if texto != "Não informado" else ""
                )
                self.botao_copiar_codigo.setEnabled(
                    bool(self._codigo_car_copiavel)
                    and texto != "Campo ausente"
                )
            else:
                widget.setText(texto)
        self.mensagem_ficha.setText("Imóvel selecionado.")

    def _formatar_atributo(self, nome, valor):
        if self._valor_nulo(valor):
            return "Não informado"
        if isinstance(valor, str) and not valor.strip():
            return "Não informado"

        if nome == "num_area":
            if isinstance(valor, bool):
                return "Valor inválido"
            try:
                area = float(valor)
            except (TypeError, ValueError, OverflowError):
                return "Valor inválido"
            if not math.isfinite(area):
                return "Valor inválido"
            return "{:,.2f} ha".format(area).replace(",", "X").replace(
                ".", ","
            ).replace("X", ".")

        if nome == "ind_status":
            codigo = str(valor).strip()
            if codigo.upper() == "AT":
                return "Ativo (AT)"
            if codigo.upper() == "PE":
                return "Pendente (PE)"
            return codigo or "Não informado"

        if nome == "dat_atuali":
            return self._formatar_data(valor)

        texto = str(valor).strip()
        return texto or "Não informado"

    @staticmethod
    def _formatar_data(valor):
        if hasattr(valor, "isValid") and hasattr(valor, "toString"):
            if not valor.isValid():
                return "Data inválida"
            return valor.toString("dd/MM/yyyy")
        if isinstance(valor, (datetime, date)):
            return valor.strftime("%d/%m/%Y")

        data = QDate.fromString(str(valor).strip(), Qt.ISODate)
        if data.isValid():
            return data.toString("dd/MM/yyyy")
        return "Data inválida"

    def _limpar_ficha(self, mensagem=None):
        self.mensagem_ficha.setText(
            mensagem
            or "Clique em Consultar imóvel no mapa e selecione um polígono."
        )
        for nome, widget in self.valores_ficha.items():
            if nome == "cod_imovel":
                widget.clear()
            else:
                widget.setText("Não informado")
        self._codigo_car_copiavel = ""
        self.botao_copiar_codigo.setEnabled(False)

    def _copiar_codigo_car(self):
        if self._codigo_car_copiavel:
            QApplication.clipboard().setText(self._codigo_car_copiavel)

    def closeEvent(self, evento):
        for thread in (
            self._thread_verificacao_atualizacao,
            self._thread_verificacao_integridade,
        ):
            if thread is not None and thread.isRunning():
                thread.requestInterruption()
        self._desativar_consulta_sigef(restaurar=True)
        self._restaurar_visualizacao_sigef()
        self._desativar_consulta(restaurar=True)
        self._desativar_selecao_car_analise(restaurar=True)
        self._desativar_selecao_confrontantes(restaurar=True)
        self._limpar_resultados_confrontantes(limpar_origem=True)
        self._limpar_resultados_intersecoes(
            limpar_imovel=True,
            atualizar_status=True,
        )
        if self._destaque_parcelas_analise is not None:
            self._destaque_parcelas_analise.liberar()
            self._destaque_parcelas_analise = None
        self._estado_destaque_analise.clear()
        for banda in self._destaques_confrontantes.values():
            banda.reset(QgsWkbTypes.PolygonGeometry)
            banda.hide()
            banda.deleteLater()
        self._destaques_confrontantes.clear()
        self._estado_confrontantes.clear()
        self._analisador_confrontantes = None
        self._analisador_espacial = None
        super().closeEvent(evento)

    def _criar_secao_legenda(self):
        secao, layout = self._criar_secao("Situação dos imóveis")
        itens = (
            ("#CE8580", "CAR pendente"),
            ("#E8C978", "Aguardando análise"),
            ("#78A995", "Ativo — análise concluída"),
            ("#B8A8CE", "Outras condições"),
        )

        for cor, texto in itens:
            linha = QHBoxLayout()
            amostra = QLabel()
            amostra.setFixedSize(16, 16)
            amostra.setStyleSheet(
                "background-color: {}; border: 1px solid #59645D;".format(
                    cor
                )
            )
            descricao = QLabel(texto)
            descricao.setWordWrap(True)
            linha.addWidget(amostra)
            linha.addWidget(descricao, 1)
            layout.addLayout(linha)

        observacao = QLabel(
            "As cores representam informações cadastrais disponíveis no "
            "SICAR, não uma certificação de regularidade ambiental."
        )
        observacao.setWordWrap(True)
        layout.addWidget(observacao)
        return secao

    @staticmethod
    def _valor_nulo(valor):
        return valor is None or (
            QgsVariantUtils is not None
            and QgsVariantUtils.isNull(valor)
        )

    def _mostrar_erro(self, mensagem):
        print("GeoCAR - SC: {}".format(mensagem))
        QMessageBox.warning(
            self,
            "GeoRuralSC — Inteligência Territorial Rural",
            mensagem,
        )

    def _camada_estadual_gerenciada(self):
        camada = self.camada_car
        if camada is None:
            return None
        try:
            if (
                not camada.isValid()
                or QgsProject.instance().mapLayer(camada.id()) is None
            ):
                return None
        except (RuntimeError, TypeError):
            return None
        try:
            localizar_camada_car = _obter_funcao_carregamento()
            camada_encontrada = localizar_camada_car(
                _CAMINHO_CAR_ESTADUAL,
                criar=False,
                camada_preferida=camada,
            )
        except (ImportError, OSError, RuntimeError, TypeError) as erro:
            self._mostrar_erro(
                "Não foi possível confirmar a camada estadual gerenciada: "
                "{}".format(erro)
            )
            return None
        return camada if camada_encontrada is camada else None

    def _ao_selecionar_municipio(self, municipio):
        if not municipio:
            return
        camada = self._camada_estadual_gerenciada()
        if camada is not None:
            self._aplicar_filtro_municipal(camada, municipio)

    def _aplicar_filtro_municipal(self, camada, municipio):
        campos = camada.fields()
        campos_necessarios = ("municipio", "ind_status", "des_condic")
        campos_ausentes = [
            nome
            for nome in campos_necessarios
            if campos.indexFromName(nome) == -1
        ]
        if campos_ausentes:
            self._mostrar_erro(
                "A camada estadual não contém o(s) campo(s) necessário(s): "
                "{}".format(", ".join(campos_ausentes))
            )
            return False

        valor_escapado = municipio.replace("'", "''")
        expressao = '"municipio" = \'{}\''.format(valor_escapado)
        subset_anterior = camada.subsetString()
        if subset_anterior == expressao:
            filtro_aplicado = True
            detalhe_erro = ""
        else:
            try:
                filtro_aplicado = camada.setSubsetString(expressao)
            except (RuntimeError, TypeError, ValueError) as erro:
                filtro_aplicado = False
                detalhe_erro = str(erro)
            else:
                detalhe_erro = ""

        if not filtro_aplicado:
            try:
                estado_restaurado = camada.setSubsetString(subset_anterior)
            except (RuntimeError, TypeError, ValueError) as erro:
                estado_restaurado = False
                detalhe_restauracao = str(erro)
            else:
                detalhe_restauracao = ""

            mensagem = (
                "Não foi possível aplicar o filtro para '{}'. A expressão "
                "anterior {}.".format(
                    municipio,
                    "foi restaurada"
                    if estado_restaurado
                    else "não pôde ser restaurada",
                )
            )
            if detalhe_erro:
                mensagem += " Erro: {}".format(detalhe_erro)
            if detalhe_restauracao:
                mensagem += " Erro ao restaurar: {}".format(
                    detalhe_restauracao
                )
            self._mostrar_erro(mensagem)
            return False

        if self._camada_estadual_gerenciada() is camada:
            camada.setName("{} Status CAR".format(municipio))

        camada.triggerRepaint()
        if self.ferramenta_identificacao is not None:
            self.ferramenta_identificacao.limpar_destaque()
        self._limpar_ficha(
            "Filtro aplicado para {}. Selecione um imóvel no mapa "
            "para consultar os detalhes.".format(municipio)
        )

        try:
            self._atualizar_indicadores(camada)
        except (RuntimeError, TypeError, ValueError) as erro:
            self._mostrar_erro(
                "O filtro para '{}' foi aplicado, mas não foi possível "
                "atualizar os indicadores: {}".format(municipio, erro)
            )

        try:
            self._ajustar_zoom_camada_filtrada(camada)
        except (QgsCsException, RuntimeError, TypeError, ValueError) as erro:
            self._mostrar_erro(
                "O filtro e os indicadores de '{}' foram atualizados, mas "
                "não foi possível ajustar o zoom: {}".format(
                    municipio,
                    erro,
                )
            )
        return True

    def _atualizar_indicadores(self, camada):
        campos = camada.fields()
        indices = {
            nome: campos.indexFromName(nome)
            for nome in ("ind_status", "des_condic")
        }
        campos_ausentes = [
            nome for nome, indice in indices.items() if indice == -1
        ]
        if campos_ausentes:
            raise ValueError(
                "Campo(s) necessário(s) ausente(s): {}".format(
                    ", ".join(campos_ausentes)
                )
            )

        contagens = {
            "Imóveis cadastrados": 0,
            "Registros ativos": 0,
            "Registros pendentes": 0,
            "Aguardando análise": 0,
        }
        condicao_aguardando = "aguardando análise".casefold()

        requisicao = QgsFeatureRequest()
        requisicao.setFlags(QgsFeatureRequest.NoGeometry)
        requisicao.setSubsetOfAttributes(
            ["ind_status", "des_condic"],
            campos,
        )
        for feicao in camada.getFeatures(requisicao):
            contagens["Imóveis cadastrados"] += 1
            status = feicao.attribute("ind_status")
            condicao = feicao.attribute("des_condic")

            if not self._valor_nulo(status):
                status_normalizado = str(status).strip().upper()
                if status_normalizado == "AT":
                    contagens["Registros ativos"] += 1
                elif status_normalizado == "PE":
                    contagens["Registros pendentes"] += 1

            if (
                not self._valor_nulo(condicao)
                and str(condicao).strip().casefold()
                == condicao_aguardando
            ):
                contagens["Aguardando análise"] += 1

        for nome, quantidade in contagens.items():
            self.valores_indicadores[nome].setText(
                "{:,}".format(quantidade).replace(",", ".")
            )

    def _ajustar_zoom_camada_filtrada(self, camada):
        if camada.featureCount() == 0:
            return

        projeto = QgsProject.instance()
        transformacao = QgsCoordinateTransform(
            camada.crs(),
            projeto.crs(),
            projeto.transformContext(),
        )
        extensao = transformacao.transformBoundingBox(camada.extent())
        if extensao.isEmpty():
            return
        extensao.scale(1.05)

        canvas = self.iface.mapCanvas()
        canvas.setExtent(extensao)
        canvas.refresh()

    def _carregar_imoveis_estaduais(self):
        caminho = _CAMINHO_CAR_ESTADUAL
        if not os.path.isfile(caminho):
            self._mostrar_erro(
                "O GeoPackage estadual do CAR não foi encontrado:\n{}".format(
                    caminho
                )
            )
            return

        try:
            carregar_camada_car = _obter_funcao_carregamento()
            camada = carregar_camada_car(
                caminho,
                camada_preferida=self.camada_car,
            )
        except (ImportError, OSError, RuntimeError) as erro:
            self._mostrar_erro(
                "Não foi possível carregar os imóveis estaduais: {}".format(
                    erro
                )
            )
            return

        if (
            camada is None
            or not camada.isValid()
            or QgsProject.instance().mapLayer(camada.id()) is None
        ):
            self._mostrar_erro(
                "Não foi possível abrir a camada estadual AREA_IMOVEL "
                "válida."
            )
            return

        simbologia_aplicada = False
        try:
            aplicar_simbologia_car = _obter_funcao_simbologia()
            simbologia_aplicada = aplicar_simbologia_car(camada)
        except (ImportError, OSError, RuntimeError, ValueError) as erro:
            print(
                "GeoCAR - SC: não foi possível aplicar a simbologia: "
                "{}".format(erro)
            )

        self.camada_car = camada
        self.botao_consultar.setEnabled(True)
        self._atualizar_controles_confrontantes()
        no_camada = QgsProject.instance().layerTreeRoot().findLayer(
            camada.id()
        )
        if no_camada is not None:
            no_camada.setItemVisibilityChecked(True)
        self.iface.setActiveLayer(camada)
        self.campo_arquivo.setText(os.path.basename(caminho))

        municipio = self.seletor_municipio.currentText()
        if municipio:
            self._aplicar_filtro_municipal(camada, municipio)
        self._atualizar_controles_analise()

        print("GeoCAR - SC: imóveis estaduais carregados com sucesso.")
        if not simbologia_aplicada:
            QMessageBox.warning(
                self,
                "GeoRuralSC — Inteligência Territorial Rural",
                "Os imóveis foram carregados, mas a simbologia cadastral "
                "não pôde ser aplicada. Consulte o Console Python do QGIS.",
            )

    def _recuperar_camada_estadual(self):
        if self._camada_estadual_gerenciada() is not None:
            return

        try:
            localizar_camada_car = _obter_funcao_carregamento()
            camada = localizar_camada_car(
                _CAMINHO_CAR_ESTADUAL,
                criar=False,
                camada_preferida=self.camada_car,
            )
        except (ImportError, OSError, RuntimeError, TypeError) as erro:
            self._mostrar_erro(
                "Não foi possível recuperar a camada estadual existente: "
                "{}".format(erro)
            )
            return

        if camada is None:
            self.camada_car = None
            return

        self.camada_car = camada
        self.botao_consultar.setEnabled(True)
        self._atualizar_controles_confrontantes()
        no_camada = QgsProject.instance().layerTreeRoot().findLayer(
            camada.id()
        )
        if no_camada is not None:
            no_camada.setItemVisibilityChecked(True)
        self.campo_arquivo.setText(os.path.basename(_CAMINHO_CAR_ESTADUAL))

        municipio = self.seletor_municipio.currentText()
        if municipio:
            self._aplicar_filtro_municipal(camada, municipio)

    @staticmethod
    def _criar_rodape():
        rodape = QWidget()
        layout = QVBoxLayout(rodape)
        layout.setContentsMargins(0, 8, 0, 0)

        nome = QLabel("GeoRuralSC — Inteligência Territorial Rural")
        nome.setObjectName("rodapeGeoCAR")
        nome.setWordWrap(True)
        credito = QLabel("Desenvolvido por Eng. Letícia Nery")
        credito.setObjectName("rodapeGeoCAR")
        credito.setWordWrap(True)
        layout.addWidget(nome)
        layout.addWidget(credito)
        return rodape


def _limpar_referencia_painel(_objeto=None):
    global _painel_geocar
    _painel_geocar = None


def abrir_painel_geocar(iface):
    """Abre ou exibe o painel GeoCAR - SC no QGIS."""

    global _painel_geocar

    janela_principal = iface.mainWindow()
    painel = _painel_geocar
    if painel is None:
        painel = janela_principal.findChild(GeoCARPainel, _OBJECT_NAME)
        if painel is not None:
            painel.destroyed.connect(_limpar_referencia_painel)

    if painel is None:
        painel = GeoCARPainel(janela_principal)
        painel.destroyed.connect(_limpar_referencia_painel)
        iface.addDockWidget(Qt.RightDockWidgetArea, painel)

    painel.iface = iface
    painel._recuperar_camada_estadual()
    _painel_geocar = painel
    painel.show()
    painel.raise_()
    painel.activateWindow()
    return painel
