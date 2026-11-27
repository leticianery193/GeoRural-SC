import hashlib
import importlib.util
import os
import re
import stat


_NOME_ARQUIVO_ESTADUAL = "SC_AREA_IMOVEL.gpkg"
_TAMANHO_BLOCO = 4 * 1024 * 1024
_PADRAO_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def _obter_leitor_manifesto():
    try:
        from .metadados_car import ler_manifesto
    except ImportError:
        try:
            from metadados_car import ler_manifesto
        except ImportError:
            caminho_modulo = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "metadados_car.py",
            )
            especificacao = importlib.util.spec_from_file_location(
                "geocar_metadados_car",
                caminho_modulo,
            )
            if especificacao is None or especificacao.loader is None:
                raise ImportError(
                    "Não foi possível localizar src/metadados_car.py."
                )
            modulo = importlib.util.module_from_spec(especificacao)
            especificacao.loader.exec_module(modulo)
            ler_manifesto = modulo.ler_manifesto
    return ler_manifesto


def _resultado(
    estado,
    mensagem,
    caminho=None,
    tamanho_registrado=None,
    tamanho_calculado=None,
    sha256_registrado=None,
    sha256_calculado=None,
):
    return {
        "estado": estado,
        "caminho_arquivo": caminho,
        "tamanho_registrado_bytes": tamanho_registrado,
        "tamanho_calculado_bytes": tamanho_calculado,
        "sha256_registrado": sha256_registrado,
        "sha256_calculado": sha256_calculado,
        "mensagem": mensagem,
    }


def _identidade_arquivo(metadados):
    dispositivo = getattr(metadados, "st_dev", None)
    inode = getattr(metadados, "st_ino", None)
    if dispositivo is None or inode in (None, 0):
        return None
    return dispositivo, inode


def _assinatura_arquivo(metadados):
    return (
        metadados.st_size,
        metadados.st_mtime_ns,
        _identidade_arquivo(metadados),
    )


def _caminho_dados_padrao():
    raiz_projeto = os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(raiz_projeto, "dados")


def verificar_integridade(caminho_manifesto=None, diretorio_dados=None):
    """Compara o GeoPackage local com as referências do manifesto."""

    try:
        ler_manifesto = _obter_leitor_manifesto()
        if caminho_manifesto is None:
            manifesto = ler_manifesto()
        else:
            manifesto = ler_manifesto(caminho_manifesto)
    except (ImportError, OSError, ValueError, TypeError) as erro:
        return _resultado(
            "referencia_ausente"
            if isinstance(erro, FileNotFoundError)
            else "erro",
            "Não foi possível ler o manifesto local: {}.".format(erro),
        )

    nome_arquivo = manifesto.get("local_filename")
    if nome_arquivo != _NOME_ARQUIVO_ESTADUAL:
        return _resultado(
            "erro",
            "O manifesto não referencia o arquivo estadual esperado "
            "{}.".format(_NOME_ARQUIVO_ESTADUAL),
        )

    if (
        not isinstance(nome_arquivo, str)
        or os.path.basename(nome_arquivo) != nome_arquivo
        or "/" in nome_arquivo
        or "\\" in nome_arquivo
    ):
        return _resultado(
            "erro",
            "O nome do arquivo no manifesto não é um nome de arquivo "
            "local válido.",
        )

    diretorio_dados = (
        _caminho_dados_padrao()
        if diretorio_dados is None
        else os.path.abspath(os.fspath(diretorio_dados))
    )
    caminho_arquivo = os.path.abspath(
        os.path.join(
            diretorio_dados,
            "originais",
            nome_arquivo,
        )
    )
    tamanho_registrado = manifesto.get("file_size_bytes")
    sha256_registrado = manifesto.get("sha256")

    if (
        type(tamanho_registrado) is not int
        or tamanho_registrado < 0
        or not isinstance(sha256_registrado, str)
        or _PADRAO_SHA256.fullmatch(sha256_registrado) is None
    ):
        return _resultado(
            "referencia_ausente",
            "O manifesto não contém tamanho e SHA-256 válidos para "
            "comparação.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            sha256_registrado=sha256_registrado,
        )

    try:
        metadados_antes = os.stat(caminho_arquivo)
    except FileNotFoundError:
        return _resultado(
            "arquivo_ausente",
            "O GeoPackage estadual não foi encontrado no caminho esperado.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            sha256_registrado=sha256_registrado,
        )
    except OSError as erro:
        return _resultado(
            "erro",
            "Não foi possível consultar os metadados do arquivo: {}.".format(
                erro
            ),
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            sha256_registrado=sha256_registrado,
        )

    if not stat.S_ISREG(metadados_antes.st_mode):
        return _resultado(
            "erro",
            "O caminho do GeoPackage não aponta para um arquivo regular.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=metadados_antes.st_size,
            sha256_registrado=sha256_registrado,
        )

    caminho_wal = caminho_arquivo + "-wal"
    if os.path.exists(caminho_wal):
        return _resultado(
            "inconclusivo",
            "Existe um arquivo SQLite auxiliar -wal; podem haver "
            "alterações ainda não incorporadas ao GeoPackage principal.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=metadados_antes.st_size,
            sha256_registrado=sha256_registrado,
        )

    tamanho_calculado = 0
    hash_calculado = hashlib.sha256()
    try:
        with open(caminho_arquivo, "rb") as arquivo:
            descritor_antes = os.fstat(arquivo.fileno())
            if _assinatura_arquivo(descritor_antes) != _assinatura_arquivo(
                metadados_antes
            ):
                return _resultado(
                    "inconclusivo",
                    "O arquivo mudou antes do início da leitura; "
                    "a verificação foi interrompida.",
                    caminho=caminho_arquivo,
                    tamanho_registrado=tamanho_registrado,
                    tamanho_calculado=descritor_antes.st_size,
                    sha256_registrado=sha256_registrado,
                )

            while True:
                bloco = arquivo.read(_TAMANHO_BLOCO)
                if not bloco:
                    break
                tamanho_calculado += len(bloco)
                hash_calculado.update(bloco)

            descritor_depois = os.fstat(arquivo.fileno())
        metadados_depois = os.stat(caminho_arquivo)
    except OSError as erro:
        return _resultado(
            "erro",
            "Falha ao ler o GeoPackage em modo binário: {}.".format(erro),
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=tamanho_calculado or None,
            sha256_registrado=sha256_registrado,
            sha256_calculado=(
                hash_calculado.hexdigest()
                if tamanho_calculado
                else None
            ),
        )

    sha256_calculado = hash_calculado.hexdigest()
    mudou_durante_leitura = (
        _assinatura_arquivo(descritor_antes)
        != _assinatura_arquivo(descritor_depois)
        or _assinatura_arquivo(metadados_antes)
        != _assinatura_arquivo(metadados_depois)
    )
    if mudou_durante_leitura:
        return _resultado(
            "inconclusivo",
            "O arquivo mudou durante a verificação; o resultado não é "
            "conclusivo.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=tamanho_calculado,
            sha256_registrado=sha256_registrado,
            sha256_calculado=sha256_calculado,
        )

    if os.path.exists(caminho_wal):
        return _resultado(
            "inconclusivo",
            "Foi detectado um arquivo SQLite auxiliar -wal durante a "
            "verificação; podem haver alterações ainda não incorporadas "
            "ao GeoPackage principal.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=tamanho_calculado,
            sha256_registrado=sha256_registrado,
            sha256_calculado=sha256_calculado,
        )

    if (
        tamanho_calculado != tamanho_registrado
        or sha256_calculado.lower() != sha256_registrado.lower()
    ):
        return _resultado(
            "divergente",
            "O tamanho ou o SHA-256 do arquivo difere da referência "
            "registrada localmente. Esta comparação não verifica "
            "autenticidade oficial do SICAR.",
            caminho=caminho_arquivo,
            tamanho_registrado=tamanho_registrado,
            tamanho_calculado=tamanho_calculado,
            sha256_registrado=sha256_registrado,
            sha256_calculado=sha256_calculado,
        )

    return _resultado(
        "integro",
        "O tamanho e o SHA-256 coincidem com os valores registrados "
        "localmente. Isso não comprova autenticidade oficial do SICAR.",
        caminho=caminho_arquivo,
        tamanho_registrado=tamanho_registrado,
        tamanho_calculado=tamanho_calculado,
        sha256_registrado=sha256_registrado,
        sha256_calculado=sha256_calculado,
    )
