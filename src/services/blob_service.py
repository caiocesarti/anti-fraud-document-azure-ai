from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Protocol
from uuid import uuid4

from azure.core.exceptions import (
    AzureError,
    ResourceExistsError,
    ResourceNotFoundError,
    ServiceRequestError,
)
from azure.storage.blob import BlobServiceClient

from services.errors import BlobStorageError, InvalidFileError, FileSizeError
from utils.config import get_config

logger = logging.getLogger(__name__)

# Constantes de configuração
MAX_FILE_SIZE_MB = 10  # Limite de 10MB por upload
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png'}


class ReadableBinary(Protocol):
    """
    Contrato mínimo de um arquivo binário que pode ser lido pelo SDK.
    
    Protocol permite duck typing seguro sem depender de classes concretas.
    """
    def read(self, size: int = -1) -> bytes: ...
    def seek(self, offset: int, whence: int = 0) -> int: ...  # Necessário para retry
    def tell(self) -> int: ...


@lru_cache(maxsize=1)
def _get_blob_service_client() -> BlobServiceClient:
    """
    Cria e cacheia o BlobServiceClient (Singleton Pattern).
    
    Evita recriar o client a cada upload, melhorando performance
    e reduzindo overhead de conexões.
    
    Returns:
        BlobServiceClient: Cliente único compartilhado pela aplicação
    """
    cfg = get_config()
    return BlobServiceClient.from_connection_string(
        cfg.azure_storage_connection_string.get_secret_value()
    )


def _sanitize_filename(filename: str) -> str:
    """
    Sanitiza o nome do arquivo para prevenir path traversal e caracteres inválidos.
    
    Remove:
    - Caracteres especiais (apenas alfanuméricos, hífens, underscores, pontos)
    - Path separators (/, \\)
    - Sequências perigosas (.., ./)
    
    Args:
        filename: Nome original do arquivo
    
    Returns:
        str: Nome sanitizado seguro para uso no Azure Blob
    
    Raises:
        InvalidFileError: Se o nome ficar vazio após sanitização
    """
    # Remove path traversal
    filename = filename.replace('..', '').replace('/', '').replace('\\', '')
    
    # Mantém apenas caracteres seguros: a-z, A-Z, 0-9, hífen, underscore, ponto
    sanitized = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
    
    # Remove múltiplos pontos consecutivos
    sanitized = re.sub(r'\.{2,}', '.', sanitized)
    
    if not sanitized or sanitized == '.':
        raise InvalidFileError(
            "Nome de arquivo inválido após sanitização",
            details={"original_filename": filename}
        )
    
    return sanitized


def _validate_file_extension(filename: str) -> None:
    """
    Valida se a extensão do arquivo é permitida.
    
    Args:
        filename: Nome do arquivo
    
    Raises:
        InvalidFileError: Se extensão não for permitida
    """
    extension = filename[filename.rfind('.'):].lower() if '.' in filename else ''
    
    if extension not in ALLOWED_EXTENSIONS:
        raise InvalidFileError(
            f"Extensão de arquivo não suportada: {extension}",
            details={
                "filename": filename,
                "allowed_extensions": list(ALLOWED_EXTENSIONS)
            }
        )


def _get_file_size(file: ReadableBinary) -> int:
    """
    Obtém o tamanho do arquivo sem consumi-lo.
    
    Args:
        file: Objeto de arquivo binário
    
    Returns:
        int: Tamanho do arquivo em bytes
    """
    current_position = file.tell()
    file.seek(0, 2)  # Vai para o final
    size = file.tell()
    file.seek(current_position)  # Volta para posição original
    return size


def upload_blob(file: ReadableBinary, file_name: str) -> str:
    """
    Faz upload seguro do arquivo para Azure Blob Storage.
    
    Features:
    - Sanitização automática do nome do arquivo
    - Validação de extensão e tamanho
    - Geração de nome único (UUID) para evitar colisões
    - Error handling granular com exceções tipadas
    - Logging estruturado com contexto
    
    Args:
        file: Objeto de arquivo binário (ex: UploadedFile do Streamlit)
        file_name: Nome original do arquivo
    
    Returns:
        str: URL pública do blob uploadado
    
    Raises:
        InvalidFileError: Extensão não permitida ou nome inválido
        FileSizeError: Arquivo excede tamanho máximo
        BlobStorageError: Erro de comunicação com Azure Storage
    
    Exemplo:
        >>> with open("card.jpg", "rb") as f:
        ...     url = upload_blob(f, "card.jpg")
        >>> print(url)
        'https://mystorage.blob.core.windows.net/cards/abc123-card.jpg'
    """
    cfg = get_config()
    
    # ========================================================================
    # VALIDAÇÕES
    # ========================================================================
    
    # 1. Valida extensão do arquivo
    _validate_file_extension(file_name)
    
    # 2. Valida tamanho do arquivo
    file_size = _get_file_size(file)
    if file_size > MAX_FILE_SIZE_BYTES:
        raise FileSizeError(
            f"Arquivo muito grande: {file_size / 1024 / 1024:.2f}MB (máximo: {MAX_FILE_SIZE_MB}MB)",
            file_size=file_size,
            max_size=MAX_FILE_SIZE_BYTES
        )
    
    if file_size == 0:
        raise InvalidFileError(
            "Arquivo vazio (0 bytes)",
            details={"filename": file_name}
        )
    
    # 3. Sanitiza e gera nome único
    safe_filename = _sanitize_filename(file_name)
    unique_blob_name = f"{uuid4().hex[:8]}-{safe_filename}"
    
    # ========================================================================
    # UPLOAD
    # ========================================================================
    
    logger.info(
        "Iniciando upload de blob",
        extra={
            "original_filename": file_name,
            "blob_name": unique_blob_name,
            "file_size_bytes": file_size,
            "container": cfg.container_name,
        }
    )
    
    try:
        blob_service_client = _get_blob_service_client()
        blob_client = blob_service_client.get_blob_client(
            container=cfg.container_name,
            blob=unique_blob_name,
        )
        
        # Reset file pointer para início (importante para retry)
        file.seek(0)
        
        blob_client.upload_blob(file, overwrite=True)
        
        logger.info(
            "Upload concluído com sucesso",
            extra={
                "blob_name": unique_blob_name,
                "blob_url": blob_client.url,
            }
        )
        
        return blob_client.url
    
    except ResourceNotFoundError as e:
        # Container não existe
        raise BlobStorageError(
            f"Container '{cfg.container_name}' não encontrado no Azure Storage",
            error_code="CONTAINER_NOT_FOUND",
            details={"container": cfg.container_name},
            original_error=e
        ) from e
    
    except ResourceExistsError as e:
        # Blob já existe (improvável com UUID, mas possível)
        logger.warning(
            "Blob já existe, será sobrescrito",
            extra={"blob_name": unique_blob_name}
        )
        # Tenta novamente com overwrite=True (já está configurado)
        raise BlobStorageError(
            "Falha ao sobrescrever blob existente",
            error_code="BLOB_OVERWRITE_FAILED",
            details={"blob_name": unique_blob_name},
            original_error=e
        ) from e
    
    except ServiceRequestError as e:
        # Erro de rede/timeout
        raise BlobStorageError(
            "Erro de comunicação com Azure Storage (timeout ou rede)",
            error_code="NETWORK_ERROR",
            details={"blob_name": unique_blob_name},
            original_error=e
        ) from e
    
    except AzureError as e:
        # Erro genérico de Azure (autenticação, permissões, etc)
        logger.error(
            "Erro de API Azure Storage",
            extra={
                "blob_name": unique_blob_name,
                "error_type": type(e).__name__,
                "error_message": str(e),
            }
        )
        raise BlobStorageError(
            f"Erro ao fazer upload para Azure Storage: {type(e).__name__}",
            error_code="AZURE_API_ERROR",
            details={"blob_name": unique_blob_name},
            original_error=e
        ) from e
    
    except Exception as e:
        # Erro inesperado (não Azure)
        logger.exception(
            "Erro inesperado no upload do blob",
            extra={
                "blob_name": unique_blob_name,
                "container": cfg.container_name,
            }
        )
        raise BlobStorageError(
            f"Erro inesperado durante upload: {type(e).__name__}",
            error_code="UNEXPECTED_ERROR",
            details={"blob_name": unique_blob_name},
            original_error=e
        ) from e