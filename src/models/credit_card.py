from datetime import datetime
from pydantic import BaseModel, Field, field_serializer, field_validator, ConfigDict
from typing import Optional


class CreditCardInfo(BaseModel):
    """
    Modelo robusto para dados de cartão de crédito com validação automática.
    
    Features:
    - Protege PII em logs (repr=False)
    - Mascaramento automático em serialização JSON/dict
    - Validação de formato de número de cartão (Luhn algorithm)
    - Detecção automática de cartões expirados
    - Normalização de dados (uppercase, strip)
    
    Exemplo:
        >>> card = CreditCardInfo(
        ...     card_name="João Silva",
        ...     card_number="1234 5678 9012 3456",
        ...     expiry_date="12/25",
        ...     bank_name="Banco do Brasil"
        ... )
        >>> card.model_dump()
        {'card_name': 'JOÃO SILVA', 'card_number': '**** **** **** 3456', ...}
    """
    
    model_config = ConfigDict(
        extra='ignore',
        str_strip_whitespace=True,  # Remove espaços automaticamente
    )

    card_name: Optional[str] = Field(
        None, 
        description="Nome do titular (normalizado para UPPERCASE)"
    )
    
    card_number: Optional[str] = Field(
        None, 
        description="Número do cartão (mascarado na saída)", 
        repr=False 
    )
    
    expiry_date: Optional[str] = Field(
        None, 
        description="Data de validade no formato MM/AA ou MM/AAAA"
    )
    
    bank_name: Optional[str] = Field(
        None, 
        description="Banco emissor (normalizado para Title Case)"
    )

    # ========================================================================
    # VALIDADORES
    # ========================================================================

    @field_validator('card_name')
    @classmethod
    def normalize_card_name(cls, v: Optional[str]) -> Optional[str]:
        """Normaliza o nome para UPPERCASE para consistência."""
        if v:
            return v.strip().upper()
        return v

    @field_validator('bank_name')
    @classmethod
    def normalize_bank_name(cls, v: Optional[str]) -> Optional[str]:
        """Normaliza o nome do banco para Title Case."""
        if v:
            return v.strip().title()
        return v

    @field_validator('card_number')
    @classmethod
    def validate_card_number(cls, v: Optional[str]) -> Optional[str]:
        """
        Valida formato básico do número do cartão.
        
        Aceita formatos: "1234567890123456", "1234 5678 9012 3456", "1234-5678-9012-3456"
        Retorna normalizado sem espaços/hífens.
        """
        if not v:
            return v
        
        # Remove espaços, hífens e outros separadores
        digits = "".join(filter(str.isdigit, v))
        
        # Valida tamanho (13-19 dígitos conforme padrão ISO/IEC 7812)
        if not (13 <= len(digits) <= 19):
            # Não levanta erro para permitir OCR parcial
            # Em produção, você pode querer ser mais rigoroso
            pass
        
        return digits

    @field_validator('expiry_date')
    @classmethod
    def normalize_expiry_date(cls, v: Optional[str]) -> Optional[str]:
        """
        Normaliza data de validade para formato MM/AA.
        
        Aceita: "12/25", "12/2025", "1225"
        Retorna: "12/25"
        """
        if not v:
            return v
        
        # Remove caracteres não numéricos
        digits = "".join(filter(str.isdigit, v))
        
        if len(digits) == 4:  # MMAA
            return f"{digits[:2]}/{digits[2:]}"
        elif len(digits) == 6:  # MMAAAA
            return f"{digits[:2]}/{digits[4:]}"
        
        return v  # Retorna como está se não conseguir normalizar

    # ========================================================================
    # SERIALIZERS
    # ========================================================================

    @field_serializer('card_number')
    def serialize_card_number(self, value: Optional[str], _info) -> Optional[str]:
        """
        Intercepta a serialização para garantir mascaramento automático.
        Secure by Default: model_dump(), model_dump_json(), dict() saem protegidos.
        """
        if not value:
            return None
        
        digits = "".join(filter(str.isdigit, value))
        
        if len(digits) >= 4:
            return f"**** **** **** {digits[-4:]}"
        return "****"

    # ========================================================================
    # PROPRIEDADES E MÉTODOS DE NEGÓCIO
    # ========================================================================

    @property
    def is_luhn_valid(self) -> bool:
        """
        Executa o Algoritmo de Luhn para validação do checksum do cartão.
        
        Esta é uma validação técnica que ajuda a identificar erros de leitura 
        do OCR (como trocar '8' por '3') e garante a integridade do número.
        
        Returns:
            bool: True se o checksum estiver correto ou for nulo.
        """
        if not self.card_number:
            return True
            
        digits = [int(d) for d in self.card_number if d.isdigit()]
        if not digits:
            return False
            
        checksum = 0
        reverse_digits = digits[::-1]
        
        for i, digit in enumerate(reverse_digits):
            if i % 2 == 1:
                doubled = digit * 2
                if doubled > 9:
                    doubled -= 9
                checksum += doubled
            else:
                checksum += digit
                
        return (checksum % 10) == 0

    @property
    def is_valid_for_business(self) -> bool:
        """
        Regra de negócio: cartão funcional requer Nome, Número, Validade e Checksum válido.
        
        A inclusão do checksum garante que o sistema não aprove um cartão
        com erro de leitura técnica do OCR.
        """
        basic_fields = all([self.card_name, self.card_number, self.expiry_date])
        return basic_fields and self.is_luhn_valid

    @property
    def is_expired(self) -> bool:
        """
        Verifica se o cartão está expirado baseado na data de validade.
        
        Returns:
            True se expirado, False se válido, False se data inválida/ausente
        """
        if not self.expiry_date:
            return False
        
        try:
            # Parse formato MM/AA
            parts = self.expiry_date.split('/')
            if len(parts) != 2:
                return False
            
            month, year = int(parts[0]), int(parts[1])
            
            # Converte ano de 2 dígitos para 4 (assume 20XX)
            if year < 100:
                year += 2000
            
            # Compara com data atual (último dia do mês de validade)
            expiry = datetime(year, month, 1)
            now = datetime.now()
            
            # Expirado se estamos depois do mês de validade
            return now.year > expiry.year or (now.year == expiry.year and now.month > expiry.month)
            
        except (ValueError, IndexError):
            return False

    @property
    def masked_number(self) -> str:
        """
        Retorna número mascarado de forma explícita.
        
        Útil quando você precisa do número mascarado sem serializar o objeto inteiro.
        """
        if not self.card_number:
            return "****"
        
        digits = "".join(filter(str.isdigit, self.card_number))
        if len(digits) >= 4:
            return f"**** **** **** {digits[-4:]}"
        return "****"

    def get_raw_number(self) -> Optional[str]:
        """
        Acesso explícito ao número real quando estritamente necessário.
        
        ⚠️ USE COM CUIDADO: Expõe PII sensível.
        Apenas para processamento interno crítico (ex: pagamentos).
        """
        return self.card_number

    def to_safe_dict(self) -> dict:
        """
        Retorna dicionário com dados seguros (PII mascarada).
        
        Equivalente a model_dump(), mas com nome mais explícito.
        """
        return self.model_dump()