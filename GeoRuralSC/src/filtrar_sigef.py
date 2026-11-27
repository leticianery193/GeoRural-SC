import re

from qgis.core import QgsFeatureRequest, QgsVectorLayer


_CAMPO_MUNICIPIO = "municipio_id"
_CAMPO_STATUS = "status"
_PROPRIEDADE_SUBSET_BASE = "geocar/sigef/subset_base"
_PROPRIEDADE_CODIGO_MUNICIPAL = "geocar/sigef/cd_mun"
_PADRAO_CODIGO_IBGE = re.compile(r"^[0-9]{7}$")
_PADRAO_FILTRO_MUNICIPAL = re.compile(
    r'^\s*"municipio_id"\s*=\s*-?\d+\s*$',
    re.IGNORECASE,
)
_PADRAO_FILTRO_COM_BASE = re.compile(
    r'^\s*\((.*)\)\s+AND\s+\("municipio_id"\s*=\s*-?\d+\)\s*$',
    re.IGNORECASE | re.DOTALL,
)


def _validar_camada(camada):
    if not isinstance(camada, QgsVectorLayer) or not camada.isValid():
        raise ValueError("A camada SIGEF não está válida.")
    ausentes = [
        campo
        for campo in (_CAMPO_MUNICIPIO, _CAMPO_STATUS)
        if camada.fields().indexFromName(campo) == -1
    ]
    if ausentes:
        raise ValueError(
            "Campo(s) necessário(s) ausente(s) na camada SIGEF: {}.".format(
                ", ".join(ausentes)
            )
        )


def _normalizar_codigo(codigo):
    if isinstance(codigo, bool):
        raise ValueError("O código municipal IBGE deve ter sete dígitos.")
    if isinstance(codigo, int):
        texto = str(codigo)
    elif isinstance(codigo, str):
        texto = codigo
    else:
        raise ValueError("O código municipal IBGE deve ter sete dígitos.")
    if _PADRAO_CODIGO_IBGE.fullmatch(texto) is None:
        raise ValueError("O código municipal IBGE deve ter sete dígitos.")
    return int(texto)


def listar_codigos_municipio(camada, subset_base=None):
    """Lista os códigos distintos presentes sem solicitar geometrias."""

    _validar_camada(camada)
    subset_anterior = camada.subsetString()
    if subset_base is None:
        subset_base = obter_subset_base(camada)
    if subset_anterior != subset_base:
        try:
            aplicado = camada.setSubsetString(subset_base)
        except (RuntimeError, TypeError, ValueError) as erro:
            raise RuntimeError(
                "Não foi possível consultar os códigos municipais "
                "disponíveis: {}.".format(erro)
            ) from erro
        if not aplicado:
            raise RuntimeError(
                "Não foi possível consultar os códigos municipais "
                "disponíveis."
            )

    codigos = set()
    try:
        campos = camada.fields()
        requisicao = QgsFeatureRequest()
        requisicao.setFlags(QgsFeatureRequest.NoGeometry)
        requisicao.setSubsetOfAttributes([_CAMPO_MUNICIPIO], campos)
        for feicao in camada.getFeatures(requisicao):
            valor = feicao.attribute(_CAMPO_MUNICIPIO)
            if valor is None:
                raise ValueError(
                    "A base SIGEF contém municipio_id nulo; o "
                    "relacionamento IBGE não é seguro."
                )
            try:
                codigos.add(_normalizar_codigo(valor))
            except ValueError as erro:
                raise ValueError(
                    "A base SIGEF contém municipio_id inválido {!r}; "
                    "o relacionamento IBGE não é seguro.".format(valor)
                ) from erro
    finally:
        if camada.subsetString() != subset_anterior:
            try:
                restaurado = camada.setSubsetString(subset_anterior)
            except (RuntimeError, TypeError, ValueError) as erro:
                raise RuntimeError(
                    "Não foi possível restaurar o filtro SIGEF após "
                    "consultar códigos: {}.".format(erro)
                ) from erro
            if not restaurado:
                raise RuntimeError(
                    "Não foi possível restaurar o filtro SIGEF após "
                    "consultar códigos."
                )
    return sorted(codigos)


def obter_subset_base(camada):
    """Retorna o subset preexistente, excluindo o filtro SIGEF gerenciado."""

    _validar_camada(camada)
    subset_salvo = camada.customProperty(
        _PROPRIEDADE_SUBSET_BASE,
        None,
    )
    if subset_salvo is not None:
        return str(subset_salvo)

    subset = camada.subsetString()
    codigo_atual = None
    if _PADRAO_FILTRO_MUNICIPAL.fullmatch(subset or ""):
        codigo_atual = re.search(r"=\s*(-?\d+)\s*$", subset).group(1)
        subset_base = ""
    else:
        correspondencia = _PADRAO_FILTRO_COM_BASE.fullmatch(subset or "")
        if correspondencia:
            subset_base = correspondencia.group(1)
            codigo_atual = re.search(
                r"=\s*(-?\d+)\)\s*$",
                subset,
            ).group(1)
        else:
            subset_base = subset

    camada.setCustomProperty(_PROPRIEDADE_SUBSET_BASE, subset_base)
    if codigo_atual is not None:
        try:
            camada.setCustomProperty(
                _PROPRIEDADE_CODIGO_MUNICIPAL,
                str(_normalizar_codigo(codigo_atual)),
            )
        except ValueError:
            pass
    return subset_base


def validar_correspondencia_codigos(camada, municipios):
    """Valida a relação exata entre CD_MUN textual e SIGEF numérico."""

    codigos_ibge = set()
    for codigo, _nome in municipios:
        if (
            not isinstance(codigo, str)
            or _PADRAO_CODIGO_IBGE.fullmatch(codigo) is None
            or codigo in codigos_ibge
        ):
            raise ValueError(
                "A malha IBGE contém um CD_MUN inválido ou duplicado: "
                "{!r}.".format(codigo)
            )
        codigos_ibge.add(codigo)

    codigos_sigef = listar_codigos_municipio(
        camada,
        obter_subset_base(camada),
    )
    codigos_sigef_texto = {str(codigo) for codigo in codigos_sigef}
    sem_correspondencia = sorted(codigos_sigef_texto - codigos_ibge)
    if sem_correspondencia:
        raise ValueError(
            "Há municipio_id SIGEF sem correspondência exata na malha "
            "IBGE: {}.".format(", ".join(sem_correspondencia[:10]))
        )
    return sorted(
        municipios,
        key=lambda item: (item[1].casefold(), item[0]),
    )


def _contar_status(camada):
    campos = camada.fields()
    requisicao = QgsFeatureRequest()
    requisicao.setFlags(QgsFeatureRequest.NoGeometry)
    requisicao.setSubsetOfAttributes([_CAMPO_STATUS], campos)

    contagens = {}
    for feicao in camada.getFeatures(requisicao):
        valor = feicao.attribute(_CAMPO_STATUS)
        status = (
            str(valor).strip()
            if valor is not None and str(valor).strip()
            else "Não informado"
        )
        contagens[status] = contagens.get(status, 0) + 1
    return dict(
        sorted(
            contagens.items(),
            key=lambda item: (item[0].casefold(), item[0]),
        )
    )


def _definir_subset(camada, subset):
    anterior = camada.subsetString()
    if anterior == subset:
        return True
    try:
        aplicado = camada.setSubsetString(subset)
    except (RuntimeError, TypeError, ValueError) as erro:
        aplicado = False
        detalhe = str(erro)
    else:
        detalhe = ""

    if aplicado:
        camada.triggerRepaint()
        return True

    try:
        restaurado = camada.setSubsetString(anterior)
    except (RuntimeError, TypeError, ValueError) as erro:
        restaurado = False
        detalhe_restauracao = str(erro)
    else:
        detalhe_restauracao = ""

    mensagem = (
        "Não foi possível aplicar o filtro SIGEF. O filtro anterior {}."
        .format("foi restaurado" if restaurado else "não foi restaurado")
    )
    if detalhe:
        mensagem += " Erro: {}".format(detalhe)
    if detalhe_restauracao:
        mensagem += " Erro ao restaurar: {}".format(detalhe_restauracao)
    raise RuntimeError(mensagem)


def obter_resumo_filtrado(camada):
    """Retorna contagem e distribuição do subset atual, sem geometrias."""

    _validar_camada(camada)
    try:
        status = _contar_status(camada)
    except (RuntimeError, TypeError, ValueError) as erro:
        raise RuntimeError(
            "Não foi possível calcular o resumo SIGEF: {}.".format(erro)
        ) from erro
    return {
        "quantidade": sum(status.values()),
        "status": status,
    }


def aplicar_filtro_municipal(
    camada,
    codigo_municipio,
    subset_base=None,
):
    """Aplica filtro por código numérico e resume as parcelas visíveis."""

    _validar_camada(camada)
    codigo = _normalizar_codigo(codigo_municipio)
    if subset_base is None:
        subset_base = obter_subset_base(camada)
    filtro = '"{}" = {}'.format(_CAMPO_MUNICIPIO, codigo)
    expressao = (
        "({}) AND ({})".format(subset_base, filtro)
        if subset_base
        else filtro
    )
    _definir_subset(camada, expressao)
    camada.setCustomProperty(
        _PROPRIEDADE_CODIGO_MUNICIPAL,
        str(codigo),
    )
    return obter_resumo_filtrado(camada)


def limpar_filtro_municipal(camada, subset_base=None):
    """Limpa o subset municipal sem modificar os dados da fonte."""

    _validar_camada(camada)
    if subset_base is None:
        subset_base = obter_subset_base(camada)
    _definir_subset(camada, subset_base)
    camada.removeCustomProperty(_PROPRIEDADE_CODIGO_MUNICIPAL)
    return obter_resumo_filtrado(camada)
