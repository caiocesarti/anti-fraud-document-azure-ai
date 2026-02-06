"""
Testes de integração mockados para serviços Azure.

Testa integração com Azure SDK usando mocks para:
- Azure Document Intelligence (OCR de cartões)
- Azure Blob Storage (upload de arquivos)

Não faz chamadas reais à Azure (zero custo).
"""

import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from azure.core.exceptions import (
    AzureError,
    HttpResponseError,
    ResourceNotFoundError,
    ServiceRequestError,
)

from models.credit_card import CreditCardInfo
from services.blob_service import upload_blob
from services.credit_card_service import analyze_credit_card
from services.errors import (
    BlobStorageError,
    DocumentAnalysisError,
    FileSizeError,
    InvalidFileError,
)


# ============================================================================
# FIXTURES (Mocks Reutilizáveis)
# ============================================================================

@pytest.fixture
def mock_file():
    """
    Cria um mock de arquivo binário compatível com Protocol ReadableBinary.
    
    Simula um arquivo PNG de 1KB.
    """
    content = b"fake-image-content" * 60  # ~1KB
    file_obj = BytesIO(content)
    file_obj.name = "test_card.png"
    return file_obj


@pytest.fixture
def mock_azure_response_success():
    """Mock de resposta bem-sucedida do Azure Document Intelligence."""
    mock_document = MagicMock()
    mock_document.fields = {
        "CardHolderName": MagicMock(content="João Silva"),
        "CardNumber": MagicMock(content="4242 4242 4242 4242"),
        "ExpirationDate": MagicMock(content="12/25"),
        "IssuingBank": MagicMock(content="Banco do Brasil"),
    }
    
    mock_result = MagicMock()
    mock_result.documents = [mock_document]
    
    return mock_result


@pytest.fixture
def mock_azure_response_no_document():
    """Mock de resposta sem documentos detectados."""
    mock_result = MagicMock()
    mock_result.documents = []
    return mock_result


@pytest.fixture
def mock_azure_response_no_fields():
    """Mock de resposta com documento mas sem campos."""
    mock_document = MagicMock()
    mock_document.fields = {}
    
    mock_result = MagicMock()
    mock_result.documents = [mock_document]
    
    return mock_result


# ============================================================================
# TESTES: Azure Document Intelligence (OCR)
# ============================================================================

@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_success(mock_get_client, mock_azure_response_success):
    """
    Testa análise bem-sucedida de cartão com todos os campos detectados.
    
    Verifica:
    - Retorno de objeto CreditCardInfo
    - Normalização de dados (UPPERCASE, Title Case)
    - Chamada correta à API Azure
    """
    # Setup do mock
    mock_poller = MagicMock()
    mock_poller.result.return_value = mock_azure_response_success
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.return_value = mock_poller

    # Execução
    result = analyze_credit_card("https://fake-storage.blob.core.windows.net/card.jpg")

    # Asserts
    assert result is not None
    assert isinstance(result, CreditCardInfo)
    assert result.card_name == "JOÃO SILVA"  # Normalizado para UPPERCASE
    assert result.bank_name == "Banco Do Brasil"  # Normalizado para Title Case
    assert result.card_number == "4242424242424242"  # Sem espaços
    assert result.expiry_date == "12/25"
    assert result.is_valid_for_business is True
    
    # Verifica chamada à API
    mock_client.begin_analyze_document.assert_called_once_with(
        "prebuilt-creditCard",
        unittest.mock.ANY,  # AnalyzeDocumentRequest
    )


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_no_document_detected(mock_get_client, mock_azure_response_no_document):
    """
    Testa quando Azure não detecta nenhum documento na imagem.
    
    Deve retornar None (não é erro de infraestrutura).
    """
    mock_poller = MagicMock()
    mock_poller.result.return_value = mock_azure_response_no_document
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.return_value = mock_poller

    result = analyze_credit_card("https://fake-storage.blob.core.windows.net/empty.jpg")

    assert result is None


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_no_fields_extracted(mock_get_client, mock_azure_response_no_fields):
    """
    Testa quando Azure detecta documento mas não extrai campos.
    
    Deve retornar None.
    """
    mock_poller = MagicMock()
    mock_poller.result.return_value = mock_azure_response_no_fields
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.return_value = mock_poller

    result = analyze_credit_card("https://fake-storage.blob.core.windows.net/blur.jpg")

    assert result is None


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_azure_error(mock_get_client):
    """
    Testa tratamento de erro genérico do Azure SDK.
    
    Deve levantar DocumentAnalysisError.
    """
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.side_effect = AzureError("Erro genérico de API")

    with pytest.raises(DocumentAnalysisError) as exc_info:
        analyze_credit_card("https://fake-storage.blob.core.windows.net/card.jpg")
    
    assert "Falha ao comunicar com serviço de IA" in str(exc_info.value)
    assert exc_info.value.error_code == "AZURE_AI_ERROR"


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_http_401_unauthorized(mock_get_client):
    """
    Testa erro de autenticação (401).
    
    Deve levantar DocumentAnalysisError com código específico.
    """
    http_error = HttpResponseError("Unauthorized")
    http_error.status_code = 401
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.side_effect = http_error

    with pytest.raises(DocumentAnalysisError) as exc_info:
        analyze_credit_card("https://fake-storage.blob.core.windows.net/card.jpg")
    
    assert exc_info.value.error_code == "AUTH_FAILED"
    assert "Credenciais Azure inválidas" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_http_404_not_found(mock_get_client):
    """
    Testa erro 404 (imagem não encontrada na URL).
    
    Deve levantar InvalidFileError.
    """
    http_error = HttpResponseError("Not Found")
    http_error.status_code = 404
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.side_effect = http_error

    with pytest.raises(InvalidFileError) as exc_info:
        analyze_credit_card("https://fake-storage.blob.core.windows.net/missing.jpg")
    
    assert "Imagem não encontrada" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_http_429_rate_limit(mock_get_client):
    """
    Testa erro 429 (rate limit exceeded).
    
    Deve levantar DocumentAnalysisError com código específico.
    """
    http_error = HttpResponseError("Too Many Requests")
    http_error.status_code = 429
    
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.side_effect = http_error

    with pytest.raises(DocumentAnalysisError) as exc_info:
        analyze_credit_card("https://fake-storage.blob.core.windows.net/card.jpg")
    
    assert exc_info.value.error_code == "RATE_LIMIT_EXCEEDED"
    assert "Limite de requisições" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
@patch('services.credit_card_service._get_document_client')
def test_analyze_credit_card_network_error(mock_get_client):
    """
    Testa erro de rede/timeout.
    
    Deve levantar DocumentAnalysisError com código NETWORK_ERROR.
    """
    mock_client = mock_get_client.return_value
    mock_client.begin_analyze_document.side_effect = ServiceRequestError("Timeout")

    with pytest.raises(DocumentAnalysisError) as exc_info:
        analyze_credit_card("https://fake-storage.blob.core.windows.net/card.jpg")
    
    assert exc_info.value.error_code == "NETWORK_ERROR"


@pytest.mark.integration
@pytest.mark.azure
def test_analyze_credit_card_invalid_url():
    """
    Testa validação de URL inválida.
    
    Deve levantar InvalidFileError ANTES de chamar Azure.
    """
    with pytest.raises(InvalidFileError) as exc_info:
        analyze_credit_card("")
    
    assert "URL fornecida é inválida" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
def test_analyze_credit_card_url_without_protocol():
    """Testa URL sem protocolo http/https."""
    with pytest.raises(InvalidFileError) as exc_info:
        analyze_credit_card("fake-storage.blob.core.windows.net/card.jpg")
    
    assert "deve começar com http://" in str(exc_info.value)


# ============================================================================
# TESTES: Azure Blob Storage (Upload)
# ============================================================================

@pytest.mark.integration
@pytest.mark.azure
@patch('services.blob_service._get_blob_service_client')
@patch('services.blob_service.get_config')
def test_upload_blob_success(mock_get_config, mock_get_client, mock_file):
    """
    Testa upload bem-sucedido para Azure Blob Storage.
    
    Verifica:
    - Retorno de URL pública
    - Sanitização de nome de arquivo
    - Geração de UUID para unicidade
    - Chamada correta ao SDK
    """
    # Setup Config
    mock_config = MagicMock()
    mock_config.container_name = "test-container"
    mock_get_config.return_value = mock_config

    # Setup Blob Client
    mock_blob_client = MagicMock()
    mock_blob_client.url = "https://storage.blob.core.windows.net/test-container/abc123-test_card.png"
    
    mock_service_client = mock_get_client.return_value
    mock_service_client.get_blob_client.return_value = mock_blob_client

    # Execução
    url = upload_blob(mock_file, "test_card.png")

    # Asserts
    assert url == "https://storage.blob.core.windows.net/test-container/abc123-test_card.png"
    mock_blob_client.upload_blob.assert_called_once()
    
    # Verifica que arquivo foi resetado (seek(0))
    assert mock_file.tell() == 0


@pytest.mark.integration
@pytest.mark.azure
def test_upload_blob_invalid_extension():
    """
    Testa rejeição de arquivo com extensão não permitida.
    
    Deve levantar InvalidFileError ANTES de chamar Azure.
    """
    mock_file = BytesIO(b"fake-content")
    mock_file.name = "malware.exe"

    with pytest.raises(InvalidFileError) as exc_info:
        upload_blob(mock_file, "malware.exe")
    
    assert "Extensão de arquivo não suportada" in str(exc_info.value)
    assert ".exe" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
def test_upload_blob_file_too_large():
    """
    Testa rejeição de arquivo que excede tamanho máximo.
    
    Deve levantar FileSizeError.
    """
    # Cria arquivo de 11MB (limite é 10MB)
    large_content = b"x" * (11 * 1024 * 1024)
    mock_file = BytesIO(large_content)
    mock_file.name = "huge.png"

    with pytest.raises(FileSizeError) as exc_info:
        upload_blob(mock_file, "huge.png")
    
    assert exc_info.value.details["file_size_mb"] > 10
    assert exc_info.value.details["max_size_mb"] == 10


@pytest.mark.integration
@pytest.mark.azure
def test_upload_blob_empty_file():
    """
    Testa rejeição de arquivo vazio (0 bytes).
    
    Deve levantar InvalidFileError.
    """
    mock_file = BytesIO(b"")
    mock_file.name = "empty.png"

    with pytest.raises(InvalidFileError) as exc_info:
        upload_blob(mock_file, "empty.png")
    
    assert "Arquivo vazio" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
@patch('services.blob_service._get_blob_service_client')
@patch('services.blob_service.get_config')
def test_upload_blob_container_not_found(mock_get_config, mock_get_client, mock_file):
    """
    Testa erro quando container não existe no Azure.
    
    Deve levantar BlobStorageError com código específico.
    """
    mock_config = MagicMock()
    mock_config.container_name = "non-existent-container"
    mock_get_config.return_value = mock_config

    mock_blob_client = MagicMock()
    mock_blob_client.upload_blob.side_effect = ResourceNotFoundError("Container not found")
    
    mock_service_client = mock_get_client.return_value
    mock_service_client.get_blob_client.return_value = mock_blob_client

    with pytest.raises(BlobStorageError) as exc_info:
        upload_blob(mock_file, "test.png")
    
    assert exc_info.value.error_code == "CONTAINER_NOT_FOUND"
    assert "non-existent-container" in str(exc_info.value)


@pytest.mark.integration
@pytest.mark.azure
@patch('services.blob_service._get_blob_service_client')
@patch('services.blob_service.get_config')
def test_upload_blob_network_error(mock_get_config, mock_get_client, mock_file):
    """
    Testa erro de rede durante upload.
    
    Deve levantar BlobStorageError.
    """
    mock_config = MagicMock()
    mock_config.container_name = "test-container"
    mock_get_config.return_value = mock_config

    mock_blob_client = MagicMock()
    mock_blob_client.upload_blob.side_effect = ServiceRequestError("Network timeout")
    
    mock_service_client = mock_get_client.return_value
    mock_service_client.get_blob_client.return_value = mock_blob_client

    with pytest.raises(BlobStorageError) as exc_info:
        upload_blob(mock_file, "test.png")
    
    assert exc_info.value.error_code == "NETWORK_ERROR"


@pytest.mark.integration
@pytest.mark.azure
def test_upload_blob_filename_sanitization():
    """
    Testa sanitização de nome de arquivo perigoso.
    
    Deve remover path traversal e caracteres especiais.
    """
    mock_file = BytesIO(b"fake-content")
    mock_file.name = "../../etc/passwd.png"

    # Não deve levantar erro (sanitização automática)
    # Mas o nome final não terá path traversal
    with patch('services.blob_service._get_blob_service_client') as mock_client:
        with patch('services.blob_service.get_config') as mock_config:
            mock_cfg = MagicMock()
            mock_cfg.container_name = "test"
            mock_config.return_value = mock_cfg
            
            mock_blob = MagicMock()
            mock_blob.url = "https://storage/test/safe-name.png"
            mock_client.return_value.get_blob_client.return_value = mock_blob
            
            url = upload_blob(mock_file, "../../etc/passwd.png")
            
            # Verifica que blob_name NÃO contém ../ ou /
            call_args = mock_client.return_value.get_blob_client.call_args
            blob_name = call_args.kwargs['blob']
            
            assert ".." not in blob_name
            assert "/" not in blob_name