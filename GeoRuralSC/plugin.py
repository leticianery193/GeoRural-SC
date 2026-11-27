import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QFileDialog, QMessageBox
from qgis.core import QgsSettings, QgsVectorLayer, QgsWkbTypes


_CHAVE_BASE = "GeoRuralSC/bases/{}"
_CAMADAS = {
    "car": ("AREA_IMOVEL", ("municipio", "cod_imovel")),
    "sigef": ("SIGEF_PARCELAS_SC", ("parcela_codigo", "status", "municipio_id")),
}
_CAMADAS_MUNICIPIOS = ("MUNICIPIOS_SC", "sc_municipios_2025")
_CAMPOS_MUNICIPIOS = ("CD_MUN", "NM_MUN", "CD_UF")


class GeoRuralSCPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.settings = QgsSettings()
        self.action = None
        self.action_configurar = None
        self.toolbar = None
        self._painel_geocar = None

    def initGui(self):
        icone = QIcon(
            os.path.join(os.path.dirname(__file__), "icone_georuralsc.png")
        )
        self.action = QAction(
            icone,
            "Abrir GeoRuralSC — Inteligência Territorial Rural",
            self.iface.mainWindow(),
        )
        self.action.triggered.connect(self.abrir_painel)
        self.iface.addPluginToMenu("GeoRuralSC", self.action)
        self.toolbar = self.iface.addToolBar("GeoRuralSC")
        self.toolbar.setObjectName("GeoRuralSCToolBar")
        self.toolbar.addAction(self.action)

        self.action_configurar = QAction(
            "Configurar bases do GeoRuralSC…",
            self.iface.mainWindow(),
        )
        self.action_configurar.triggered.connect(self.configurar_bases)
        self.iface.addPluginToMenu("GeoRuralSC", self.action_configurar)

    def unload(self):
        if self.action is not None:
            self.action.triggered.disconnect(self.abrir_painel)
            self.iface.removePluginMenu("GeoRuralSC", self.action)
            if self.toolbar is not None:
                self.toolbar.removeAction(self.action)
            self.action.deleteLater()
            self.action = None
        if self.action_configurar is not None:
            self.action_configurar.triggered.disconnect(self.configurar_bases)
            self.iface.removePluginMenu("GeoRuralSC", self.action_configurar)
            self.action_configurar.deleteLater()
            self.action_configurar = None
        if self.toolbar is not None:
            self.iface.mainWindow().removeToolBar(self.toolbar)
            self.toolbar.deleteLater()
            self.toolbar = None
        if self._painel_geocar is not None:
            self._painel_geocar.close()
            self.iface.removeDockWidget(self._painel_geocar)
            self._painel_geocar.deleteLater()
            self._painel_geocar = None

    def _base_configurada(self, nome):
        return self.settings.value(_CHAVE_BASE.format(nome), "", type=str)

    def _validar_camada(self, caminho, nome_camada, campos, poligonal=False):
        camada = QgsVectorLayer(
            "{}|layername={}".format(caminho, nome_camada),
            nome_camada,
            "ogr",
        )
        if not camada.isValid():
            raise ValueError(
                "A camada '{}' não foi encontrada ou não pôde ser aberta."
                .format(nome_camada)
            )
        ausentes = [
            campo for campo in campos
            if camada.fields().indexFromName(campo) == -1
        ]
        if ausentes:
            raise ValueError(
                "A camada '{}' não contém os campos necessários: {}."
                .format(nome_camada, ", ".join(ausentes))
            )
        if poligonal and camada.geometryType() != QgsWkbTypes.PolygonGeometry:
            raise ValueError(
                "A camada '{}' precisa conter geometrias poligonais."
                .format(nome_camada)
            )
        return camada

    def _validar_base(self, chave, caminho):
        if chave in _CAMADAS:
            nome_camada, campos = _CAMADAS[chave]
            self._validar_camada(
                caminho,
                nome_camada,
                campos,
                poligonal=True,
            )
            return ""

        erro_municipios = None
        for nome_camada in _CAMADAS_MUNICIPIOS:
            try:
                camada = self._validar_camada(
                    caminho,
                    nome_camada,
                    _CAMPOS_MUNICIPIOS,
                )
                if camada.crs().authid() != "EPSG:4674":
                    raise ValueError(
                        "A malha municipal deve estar em EPSG:4674."
                    )
                return nome_camada
            except ValueError as erro:
                erro_municipios = erro

        raise ValueError(
            "Nenhuma das camadas municipais esperadas "
            "(MUNICIPIOS_SC ou sc_municipios_2025) foi validada. {}"
            .format(erro_municipios)
        )

    def _selecionar_arquivo(self, titulo, atual):
        caminho, _filtro = QFileDialog.getOpenFileName(
            self.iface.mainWindow(),
            titulo,
            atual if os.path.isfile(atual) else "",
            "GeoPackage (*.gpkg)",
        )
        return caminho

    def configurar_bases(self):
        itens = (
            ("car", "Selecione o GeoPackage CAR (camada AREA_IMOVEL)"),
            ("sigef", "Selecione o GeoPackage SIGEF (camada SIGEF_PARCELAS_SC)"),
            ("municipios", "Selecione o GeoPackage da malha municipal IBGE"),
        )
        try:
            for chave, titulo in itens:
                caminho_atual = self._base_configurada(chave)
                nome_camada = ""
                validada = False
                if os.path.isfile(caminho_atual):
                    try:
                        nome_camada = self._validar_base(
                            chave,
                            caminho_atual,
                        )
                        validada = True
                    except ValueError:
                        pass
                    if validada:
                        resposta = QMessageBox.question(
                            self.iface.mainWindow(),
                            "GeoRuralSC — fonte já configurada",
                            "A fonte de {} já está configurada e válida:\n{}\n\n"
                            "Deseja reutilizá-la?".format(
                                chave.upper(),
                                caminho_atual,
                            ),
                            QMessageBox.Yes | QMessageBox.No,
                            QMessageBox.Yes,
                        )
                        if resposta == QMessageBox.Yes:
                            caminho = caminho_atual
                        else:
                            caminho = self._selecionar_arquivo(
                                titulo,
                                caminho_atual,
                            )
                            validada = False
                    else:
                        caminho = self._selecionar_arquivo(
                            titulo,
                            caminho_atual,
                        )
                else:
                    caminho = self._selecionar_arquivo(titulo, caminho_atual)
                if not caminho:
                    return
                caminho = os.path.abspath(caminho)

                if not validada:
                    nome_camada = self._validar_base(chave, caminho)
                if chave == "municipios":
                    self.settings.setValue(
                        _CHAVE_BASE.format("municipios_camada"),
                        nome_camada,
                    )

                self.settings.setValue(_CHAVE_BASE.format(chave), caminho)
                self.settings.sync()
        except (OSError, ValueError) as erro:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "GeoRuralSC — configuração inválida",
                str(erro),
            )
            return

        QMessageBox.information(
            self.iface.mainWindow(),
            "GeoRuralSC",
            "As três bases foram validadas e salvas para as próximas sessões.",
        )

    def abrir_painel(self):
        caminhos = {
            chave: self._base_configurada(chave)
            for chave in ("car", "sigef", "municipios")
        }
        camada_municipios = self._base_configurada("municipios_camada")
        if (
            not all(os.path.isfile(caminho) for caminho in caminhos.values())
            or not camada_municipios
        ):
            QMessageBox.information(
                self.iface.mainWindow(),
                "GeoRuralSC — bases necessárias",
                "Configure os GeoPackages CAR, SIGEF e municípios no menu "
                "Complementos > GeoRuralSC antes de abrir o painel.",
            )
            return

        from .src import painel_geocar

        painel_geocar.configurar_caminhos_bases(
            caminhos["car"],
            caminhos["sigef"],
            caminhos["municipios"],
            camada_municipios,
        )
        self._painel_geocar = painel_geocar.abrir_painel_geocar(self.iface)
