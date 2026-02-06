from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, Optional

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest, AnalyzeResult
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import (
    AzureError,
    HttpResponseError,
    ServiceRequestError,
)

from models.credit_card import CreditCardInfo
from services.errors import DocumentAnalysisError, InvalidFileError
from utils.config import get_config

logger = logging.getLogger(__name__)

# Constantes de configuração
DOCUMENT_MODEL = "prebuilt-creditCard"
ANALYSIS_TIMEOUT_SECONDS = 60


@lru_cache(maxsize=1)
def _get_document_client() -> DocumentIntelligenceClient:
    """
    Cria e cacheia o client do Azure Document Intelligence (Singleton).
    
    Evita recriar o client a cada análise, melhorando performance
    e reduzindo overhead de autenticação.
    
    Returns:
        DocumentIntelligenceClient: Cliente único compartilhado pela aplicação
    """
    cfg = get_config()
    credential = AzureKeyCredential(cfg.subscription_key.get_secret_value())
    return DocumentIntelligenceClient(cfg.endpoint, credential)


def _safe_field_content(field: Any) -> Optional[str]:
    """
    Extrai o conteúdo de um campo do Azure SDK de forma defensiva.
    
    Lida com múltiplos formatos:
    - Objetos DocumentField (SDK) com atributo .content
    - Dicionários com chave "content"
    - Valores None ou tipos inesperados
    
    Args:
        field: Campo retornado pela API (DocumentField ou dict)
    
    Returns:
        str: Conteúdo normalizado (stripped) ou None se vazio/ausente
    
    Exemplo:
        >>> field = DocumentField(content="  João Silva  ")
        >>> _safe_field_content(field)
        'João Silva'
    """
    if field is None:
        return None

    # Caso 1: Objeto SDK com atributo .content
    content = getattr(field, "content", None)
    if isinstance(content, str) and content.strip():
        return content.strip()

    # Caso 2: Dicionário com chave "content"
    if isinstance(field, dict):
        raw = field.get("content")
        if isinstance(raw, str) and raw.strip():
            return raw.strip()

    # Caso 3: Campo vazio ou formato desconhecido
    return None


def _validate_url(url: str) -> None:
    """
    Valida formato básico da URL.
    
    Args:
        url: URL a ser validada
    
    Raises:
        InvalidFileError: Se URL for inválida
    """
    if not isinstance(url, str) or not url.strip():
        raise InvalidFileError(
            "URL fornecida é inválida ou vazia",
            details={"url": url}
        )
    
    url_lower = url.lower()
    if not (url_lower.startswith('http://') or url_lower.startswith('https://')):
        raise InvalidFileError(
            "URL deve começar com http:// ou https://",
            details={"url": url}
        )


def _extract_fields_from_result(result: AnalyzeResult) -> Optional[dict[str, Any]]:
    """
    Extrai campos do resultado da análise de forma defensiva.
    
    Args:
        result: Resultado da análise do Azure Document Intelligence
    
    Returns:
        dict: Campos extraídos ou None se não houver documentos
    """
    documents = getattr(result, "documents", None)
    
    if not documents:
        logger.info(
            "Nenhum documento detectado na imagem",
            extra={"documents_count": 0}
        )
        return None
    
    document = documents[0]
    
    # Tenta extrair fields do objeto ou dict
    fields = getattr(document, "fields", None)
    if fields is None and isinstance(document, dict):
        fields = document.get("fields", {})
    
    if not fields:
        logger.info(
            "Documento detectado, mas sem campos extraídos",
            extra={"document_type": type(document).__name__}
        )
        return None
    
    return fields


def analyze_credit_card(card_url: str) -> Optional[CreditCardInfo]:
    """
    Analisa uma imagem de cartão de crédito usando Azure Document Intelligence.
    
    Fluxo:
    1. Valida URL
    2. Envia para Azure Document Intelligence (modelo prebuilt-creditCard)
    3. Extrai campos: CardHolderName, CardNumber, ExpirationDate, IssuingBank
    4. Retorna objeto CreditCardInfo validado
    
    Args:
        card_url: URL pública acessível da imagem do cartão
    
    Returns:
        CreditCardInfo: Dados extraídos do cartão (com validação Pydantic)
        None: Se análise teve sucesso mas não detectou documento/campos
    
    Raises:
        InvalidFileError: URL inválida ou inacessível
        DocumentAnalysisError: Falha na comunicação com Azure AI
    
    Exemplo:
        >>> url = "https://storage.blob.core.windows.net/cards/abc-card.jpg"
        >>> card = analyze_credit_card(url)
        >>> print(card.card_name)
        'JOÃO SILVA'
    """
    # ========================================================================
    # VALIDAÇÃO
    # ========================================================================
    
    _validate_url(card_url)
    card_url = card_url.strip()
    
    logger.info(
        "Iniciando análise OCR de cartão de crédito",
        extra={
            "url_length": len(card_url),
            "model": DOCUMENT_MODEL,
        }
    )
    
    # ========================================================================
    # ANÁLISE COM AZURE DOCUMENT INTELLIGENCE
    # ========================================================================
    
    try:
        document_client = _get_document_client()
        
        # Inicia análise assíncrona
        poller = document_client.begin_analyze_document(
            DOCUMENT_MODEL,
            AnalyzeDocumentRequest(url_source=card_url),
        )
        
        # Aguarda resultado (com timeout implícito do SDK)
        result = poller.result()
        
        logger.info(
            "Análise OCR concluída com sucesso",
            extra={"model": DOCUMENT_MODEL}
        )
    
    except HttpResponseError as e:
        # Erro HTTP específico (401, 403, 404, 429, 500, etc)
        status_code = getattr(e, 'status_code', 'unknown')
        
        logger.error(
            "Erro HTTP na API do Azure Document Intelligence",
            extra={
                "status_code": status_code,
                "error_message": str(e),
            }
        )
        
        if status_code == 401:
            raise DocumentAnalysisError(
                "Credenciais Azure inválidas ou expiradas",
                error_code="AUTH_FAILED",
                original_error=e
            ) from e
        elif status_code == 404:
            raise InvalidFileError(
                "Imagem não encontrada na URL fornecida",
                details={"url": card_url},
            ) from e
        elif status_code == 429:
            raise DocumentAnalysisError(
                "Limite de requisições Azure excedido (rate limit)",
                error_code="RATE_LIMIT_EXCEEDED",
                original_error=e
            ) from e
        else:
            raise DocumentAnalysisError(
                f"Erro HTTP {status_code} ao comunicar com Azure AI",
                error_code=f"HTTP_{status_code}",
                original_error=e
            ) from e
    
    except ServiceRequestError as e:
        # Erro de rede/timeout
        logger.error(
            "Erro de rede ao comunicar com Azure Document Intelligence",
            extra={"error_message": str(e)}
        )
        raise DocumentAnalysisError(
            "Erro de comunicação com Azure AI (timeout ou rede)",
            error_code="NETWORK_ERROR",
            original_error=e
        ) from e
    
    except AzureError as e:
        # Erro genérico de Azure
        logger.error(
            "Erro na API do Azure Document Intelligence",
            extra={
                "error_type": type(e).__name__,
                "error_message": str(e),
            }
        )
        raise DocumentAnalysisError(
            f"Falha ao comunicar com serviço de IA: {type(e).__name__}",
            error_code="AZURE_AI_ERROR",
            original_error=e
        ) from e
    
    except Exception as e:
        # Erro inesperado (não-Azure)
        logger.exception(
            "Erro inesperado durante análise de documento",
            extra={"url": card_url}
        )
        raise DocumentAnalysisError(
            f"Erro interno no processamento: {type(e).__name__}",
            error_code="UNEXPECTED_ERROR",
            original_error=e
        ) from e
    
    # ========================================================================
    # EXTRAÇÃO DE CAMPOS
    # ========================================================================
    
    fields = _extract_fields_from_result(result)
    
    if not fields:
        # IA processou com sucesso, mas não detectou cartão
        return None
    
    # Extrai campos com mapeamento explícito
    card_data = {
        "card_name": _safe_field_content(fields.get("CardHolderName")),
        "card_number": _safe_field_content(fields.get("CardNumber")),
        "expiry_date": _safe_field_content(fields.get("ExpirationDate")),
        "bank_name": _safe_field_content(fields.get("IssuingBank")),
    }
    
    logger.info(
        "Campos extraídos com sucesso",
        extra={
            "fields_detected": [k for k, v in card_data.items() if v is not None],
            "fields_missing": [k for k, v in card_data.items() if v is None],
        }
    )
    
    # Retorna objeto Pydantic (validação automática + normalização)
    return CreditCardInfo(**card_data)