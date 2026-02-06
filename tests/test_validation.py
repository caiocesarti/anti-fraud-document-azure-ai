"""
Testes unitários para o modelo CreditCardInfo e regras de validação.

Testa:
- Validação de campos obrigatórios (is_valid_for_business)
- Normalização automática (UPPERCASE, Title Case)
- Mascaramento de PII (card_number)
- Detecção de cartões expirados (is_expired)
- Validação de formato de data
- Serialização segura (model_dump)
"""

from datetime import datetime

import pytest
from pydantic import ValidationError

from models.credit_card import CreditCardInfo


# ============================================================================
# FIXTURES (Dados Reutilizáveis)
# ============================================================================

@pytest.fixture
def valid_card_data() -> dict:
    """Dados completos de um cartão válido."""
    return {
        "card_name": "João Silva",
        "card_number": "4242 4242 4242 4242",
        "expiry_date": "12/30",
        "bank_name": "Banco do Brasil",
    }


@pytest.fixture
def expired_card_data() -> dict:
    """Dados de um cartão expirado."""
    return {
        "card_name": "Maria Santos",
        "card_number": "4532 1500 0000 0005", # Válido via Luhn
        "expiry_date": "01/20",  # Expirado
        "bank_name": "Itaú",
    }


# ============================================================================
# TESTES DE VALIDAÇÃO DE CAMPOS OBRIGATÓRIOS
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
def test_valid_card_with_all_fields(valid_card_data):
    """
    Testa que um cartão com todos os campos obrigatórios é válido.
    
    Campos obrigatórios: card_name, card_number, expiry_date
    Campo opcional: bank_name
    """
    card = CreditCardInfo(**valid_card_data)
    
    assert card.is_valid_for_business is True
    assert card.card_name == "JOÃO SILVA"  # Normalizado para UPPERCASE
    assert card.bank_name == "Banco Do Brasil"  # Normalizado para Title Case
    assert card.expiry_date == "12/30"


@pytest.mark.unit
@pytest.mark.validation
def test_valid_card_without_bank():
    """
    Testa que um cartão SEM banco é válido (banco é opcional).
    
    Regra de negócio: Banco não é obrigatório para aprovação.
    """
    card = CreditCardInfo(
        card_name="Pedro Alves",
        card_number="4242424242424242",
        expiry_date="06/28",
        bank_name=None,
    )
    
    assert card.is_valid_for_business is True
    assert card.bank_name is None


@pytest.mark.unit
@pytest.mark.validation
def test_invalid_card_missing_name():
    """Testa rejeição de cartão sem nome do titular."""
    card = CreditCardInfo(
        card_name=None,
        card_number="1234567890123456",
        expiry_date="12/30",
        bank_name="Banco X",
    )
    
    assert card.is_valid_for_business is False


@pytest.mark.unit
@pytest.mark.validation
def test_invalid_card_missing_number():
    """Testa rejeição de cartão sem número."""
    card = CreditCardInfo(
        card_name="Ana Costa",
        card_number=None,
        expiry_date="12/30",
        bank_name="Banco Y",
    )
    
    assert card.is_valid_for_business is False


@pytest.mark.unit
@pytest.mark.validation
def test_invalid_card_missing_expiry():
    """Testa rejeição de cartão sem data de validade."""
    card = CreditCardInfo(
        card_name="Carlos Lima",
        card_number="1234567890123456",
        expiry_date=None,
        bank_name="Banco Z",
    )
    
    assert card.is_valid_for_business is False


@pytest.mark.unit
@pytest.mark.validation
def test_invalid_card_missing_all_fields():
    """Testa rejeição de cartão sem nenhum campo obrigatório."""
    card = CreditCardInfo(
        card_name=None,
        card_number=None,
        expiry_date=None,
        bank_name=None,
    )
    
    assert card.is_valid_for_business is False


# ============================================================================
# TESTES DE NORMALIZAÇÃO DE DADOS
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
def test_card_name_normalization():
    """Testa normalização de nome para UPPERCASE."""
    card = CreditCardInfo(
        card_name="  joão silva  ",
        card_number="1234567890123456",
        expiry_date="12/30",
    )
    
    assert card.card_name == "JOÃO SILVA"  # Trim + UPPERCASE


@pytest.mark.unit
@pytest.mark.validation
def test_bank_name_normalization():
    """Testa normalização de banco para Title Case."""
    card = CreditCardInfo(
        card_name="Maria",
        card_number="1234567890123456",
        expiry_date="12/30",
        bank_name="  banco do brasil  ",
    )
    
    assert card.bank_name == "Banco Do Brasil"  # Trim + Title Case


@pytest.mark.unit
@pytest.mark.validation
def test_card_number_normalization():
    """Testa normalização de número (remove espaços/hífens)."""
    card = CreditCardInfo(
        card_name="Pedro",
        card_number="1234-5678-9012-3456",
        expiry_date="12/30",
    )
    
    # Número armazenado sem separadores
    assert card.card_number == "1234567890123456"


@pytest.mark.unit
@pytest.mark.validation
@pytest.mark.parametrize("input_date,expected", [
    ("1225", "12/25"),      # MMYY
    ("122025", "12/25"),    # MMYYYY
    ("12/25", "12/25"),     # Já formatado
    ("12/2025", "12/25"),   # MM/YYYY
])
def test_expiry_date_normalization(input_date, expected):
    """Testa normalização de data de validade para formato MM/YY."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date=input_date,
    )
    
    assert card.expiry_date == expected


# ============================================================================
# TESTES DE MASCARAMENTO DE PII
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
def test_card_number_masked_in_serialization():
    """
    Testa que o número do cartão é mascarado em model_dump().
    
    Segurança: Impede vazamento de PII em logs/APIs.
    """
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date="12/30",
    )
    
    serialized = card.model_dump()
    
    assert serialized["card_number"] == "**** **** **** 3456"
    assert "1234567890123456" not in str(serialized)


@pytest.mark.unit
@pytest.mark.validation
def test_card_number_not_in_repr():
    """Testa que número não aparece em repr() (logs)."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date="12/30",
    )
    
    repr_str = repr(card)
    
    # repr=False impede que apareça
    assert "1234567890123456" not in repr_str
    assert "card_number" not in repr_str


@pytest.mark.unit
@pytest.mark.validation
def test_masked_number_property():
    """Testa property masked_number."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="9876543210123456",
        expiry_date="12/30",
    )
    
    assert card.masked_number == "**** **** **** 3456"


@pytest.mark.unit
@pytest.mark.validation
def test_get_raw_number():
    """Testa acesso explícito ao número real."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date="12/30",
    )
    
    assert card.get_raw_number() == "1234567890123456"


# ============================================================================
# TESTES DE DETECÇÃO DE EXPIRAÇÃO
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
def test_expired_card_detection(expired_card_data):
    """Testa detecção de cartão expirado."""
    card = CreditCardInfo(**expired_card_data)
    
    assert card.is_expired is True


@pytest.mark.unit
@pytest.mark.validation
def test_valid_future_card():
    """Testa que cartão com data futura não é expirado."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date="12/30",  # Ano 2030
    )
    
    assert card.is_expired is False


@pytest.mark.unit
@pytest.mark.validation
def test_current_month_not_expired():
    """Testa que cartão do mês atual não é expirado."""
    now = datetime.now()
    current_month = f"{now.month:02d}/{str(now.year)[-2:]}"
    
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date=current_month,
    )
    
    assert card.is_expired is False


@pytest.mark.unit
@pytest.mark.validation
def test_is_expired_with_invalid_date():
    """Testa que data inválida não causa erro (retorna False)."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date="INVALID",
    )
    
    # Não deve levantar exceção
    assert card.is_expired is False


@pytest.mark.unit
@pytest.mark.validation
def test_is_expired_with_none():
    """Testa que data None não é considerada expirada."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="1234567890123456",
        expiry_date=None,
    )
    
    assert card.is_expired is False


# ============================================================================
# TESTES DE EDGE CASES
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
def test_empty_string_fields():
    """Testa que strings vazias são tratadas como None."""
    card = CreditCardInfo(
        card_name="",
        card_number="",
        expiry_date="",
        bank_name="",
    )
    
    assert card.is_valid_for_business is False


@pytest.mark.unit
@pytest.mark.validation
def test_whitespace_only_fields():
    """Testa que strings com apenas espaços são normalizadas."""
    card = CreditCardInfo(
        card_name="   ",
        card_number="   ",
        expiry_date="   ",
    )
    
    # ConfigDict(str_strip_whitespace=True) remove espaços
    # Depois ficam como None ou string vazia
    assert card.is_valid_for_business is False


@pytest.mark.unit
@pytest.mark.validation
def test_card_with_special_characters_in_name():
    """Testa nome com caracteres especiais."""
    card = CreditCardInfo(
        card_name="José María O'Connor",
        card_number="4242424242424242",
        expiry_date="12/30",
    )
    
    assert card.card_name == "JOSÉ MARÍA O'CONNOR"
    assert card.is_valid_for_business is True


@pytest.mark.unit
@pytest.mark.validation
def test_to_safe_dict():
    """Testa método to_safe_dict() retorna dados mascarados."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number="4242424242424242",
        expiry_date="12/30",
    )
    
    safe_dict = card.to_safe_dict()
    
    assert safe_dict["card_number"] == "**** **** **** 4242"
    assert safe_dict["card_name"] == "TESTE"


# ============================================================================
# TESTES DE VALIDAÇÃO DE CHECKSUM (LUHN)
# ============================================================================

@pytest.mark.unit
@pytest.mark.validation
@pytest.mark.parametrize("card_number,expected", [
    ("49927398716", True),   # Exemplo clássico válido
    ("49927398717", False),  # Inválido (último dígito alterado)
    ("1234567812345670", True), # Exemplo 16 dígitos válido
    ("1234567812345678", False), # Exemplo 16 dígitos inválido
])
def test_luhn_algorithm_validation(card_number, expected):
    """Testa logicamente o algoritmo de Luhn no modelo."""
    card = CreditCardInfo(
        card_name="Teste",
        card_number=card_number,
        expiry_date="12/30"
    )
    assert card.is_luhn_valid == expected


@pytest.mark.unit
@pytest.mark.validation
def test_business_validity_requires_luhn():
    """Testa que validade de negócio depende do checksum de Luhn."""
    card = CreditCardInfo(
        card_name="JOÃO SILVA",
        card_number="1234567812345678", # Inválido via Luhn
        expiry_date="12/30"
    )
    
    assert card.is_luhn_valid is False
    assert card.is_valid_for_business is False