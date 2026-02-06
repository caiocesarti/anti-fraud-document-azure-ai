"""
Hierarquia de exceções customizadas para o sistema anti-fraude.

Organiza erros por categoria (infra, validação, negócio) para facilitar
tratamento granular e observabilidade em produção.
"""

from typing import Any, Optional


class AntifraudBaseError(Exception):
    """
    Exceção base para todos os erros do sistema anti-fraude.
    
    Atributos:
        message: Mensagem de erro legível para humanos
        error_code: Código único para rastreamento e i18n
        details: Contexto adicional (ex: campo faltante, valor inválido)
        original_error: Exceção original se for um wrapper
    """
    
    def __init__(
        self,
        message: str,
        error_code: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
        original_error: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code or self.__class__.__name__
        self.details = details or {}
        self.original_error = original_error
    
    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"message={self.message!r}, "
            f"error_code={self.error_code!r}, "
            f"details={self.details!r})"
        )
    
    def to_dict(self) -> dict[str, Any]:
        """Serializa o erro para JSON (útil para APIs REST)."""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "error_code": self.error_code,
            "details": self.details,
        }


# ============================================================================
# ERROS DE INFRAESTRUTURA (Azure, Rede, I/O)
# ============================================================================

class InfrastructureError(AntifraudBaseError):
    """Erro relacionado a falhas de infraestrutura (rede, cloud, I/O)."""
    pass


class AzureServiceError(InfrastructureError):
    """Erro de comunicação com serviços Azure (Document Intelligence, Blob Storage)."""
    pass


class BlobStorageError(AzureServiceError):
    """Erro específico de upload/download no Azure Blob Storage."""
    pass


class DocumentAnalysisError(AzureServiceError):
    """
    Erro ao processar documento com Azure Document Intelligence.
    
    Levantada quando:
    - API retorna erro HTTP (401, 429, 500, etc)
    - Timeout de processamento
    - Documento ilegível/corrompido
    - Modelo prebuilt-creditCard falha
    """
    pass


# ============================================================================
# ERROS DE VALIDAÇÃO (Input do Usuário)
# ============================================================================

class ValidationError(AntifraudBaseError):
    """Erro de validação de entrada (arquivo, formato, tamanho)."""
    pass


class InvalidFileError(ValidationError):
    """Arquivo enviado é inválido (formato não suportado, corrompido, vazio)."""
    pass


class FileSizeError(ValidationError):
    """Arquivo excede o tamanho máximo permitido."""
    
    def __init__(
        self,
        message: str,
        file_size: int,
        max_size: int,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        self.details.update({
            "file_size_bytes": file_size,
            "max_size_bytes": max_size,
            "file_size_mb": round(file_size / 1024 / 1024, 2),
            "max_size_mb": round(max_size / 1024 / 1024, 2),
        })


# ============================================================================
# ERROS DE NEGÓCIO (Regras de Domínio)
# ============================================================================

class BusinessRuleError(AntifraudBaseError):
    """Erro de violação de regra de negócio (cartão inválido, expirado)."""
    pass


class InvalidCardError(BusinessRuleError):
    """Cartão reprovado por não atender critérios de validação."""
    
    def __init__(
        self,
        message: str,
        missing_fields: Optional[list[str]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        self.details["missing_fields"] = missing_fields or []


class ExpiredCardError(BusinessRuleError):
    """Cartão expirado detectado."""
    
    def __init__(
        self,
        message: str,
        expiry_date: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, **kwargs)
        if expiry_date:
            self.details["expiry_date"] = expiry_date


# ============================================================================
# ERROS DE CONFIGURAÇÃO
# ============================================================================

class ConfigurationError(AntifraudBaseError):
    """Erro de configuração da aplicação (.env, secrets, etc)."""
    pass


class MissingCredentialsError(ConfigurationError):
    """Credenciais Azure ausentes ou inválidas."""
    pass