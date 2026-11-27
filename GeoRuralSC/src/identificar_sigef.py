from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.core import QgsProject, QgsWkbTypes
from qgis.gui import QgsMapToolIdentify, QgsRubberBand


class IdentificarSIGEF(QgsMapToolIdentify):
    def __init__(
        self,
        canvas,
        camada,
        ao_identificar,
        ao_erro,
        ao_desativar,
    ):
        super().__init__(canvas)
        self.camada = camada
        self.ao_identificar = ao_identificar
        self.ao_erro = ao_erro
        self.ao_desativar = ao_desativar
        self.destaque = QgsRubberBand(
            canvas,
            QgsWkbTypes.PolygonGeometry,
        )
        self.destaque.setColor(QColor("#432307"))
        self.destaque.setFillColor(QColor(170, 210, 159, 90))
        self.destaque.setWidth(3)
        self.destaque.hide()

    def canvasReleaseEvent(self, evento):
        if evento.button() != Qt.LeftButton:
            return

        self.limpar_destaque()
        try:
            camada_atual = QgsProject.instance().mapLayer(
                self.camada.id()
            )
            camada_disponivel = (
                camada_atual is not None
                and camada_atual.id() == self.camada.id()
                and self.camada.isValid()
            )
        except (RuntimeError, TypeError):
            camada_disponivel = False

        if not camada_disponivel:
            if self.ao_erro is not None:
                self.ao_erro(
                    "A camada SIGEF não está mais disponível no projeto."
                )
            return

        try:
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
        except (RuntimeError, TypeError, ValueError) as erro:
            if self.ao_erro is not None:
                self.ao_erro(
                    "Falha ao consultar a parcela SIGEF: {}.".format(erro)
                )
            return

        if self.ao_identificar is not None:
            try:
                self.ao_identificar(feicoes)
            except (RuntimeError, TypeError, ValueError) as erro:
                if self.ao_erro is not None:
                    self.ao_erro(
                        "Não foi possível apresentar a parcela SIGEF: "
                        "{}.".format(erro)
                    )

    def destacar_feicao(self, feicao):
        self.limpar_destaque()
        if feicao is None:
            return
        try:
            geometria = feicao.geometry()
            if geometria is None or geometria.isNull() or geometria.isEmpty():
                return
            self.destaque.setToGeometry(geometria, self.camada)
            self.destaque.show()
        except (RuntimeError, TypeError, ValueError) as erro:
            if self.ao_erro is not None:
                self.ao_erro(
                    "A parcela foi identificada, mas não foi possível "
                    "destacá-la no mapa: {}.".format(erro)
                )

    def limpar_destaque(self):
        self.destaque.reset(QgsWkbTypes.PolygonGeometry)
        self.destaque.hide()

    def limpar_callbacks(self):
        self.ao_identificar = None
        self.ao_erro = None
        self.ao_desativar = None

    def liberar(self):
        self.limpar_destaque()
        self.limpar_callbacks()
        self.destaque.deleteLater()

    def deactivate(self):
        self.limpar_destaque()
        super().deactivate()
        if self.ao_desativar is not None:
            self.ao_desativar()
