from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from typing import Any

logger = logging.getLogger(__name__)


class SecretStr:
    """
    Wrapper para segredos que nunca vazam em logs/prints.
    
    Protege secrets em __repr__, __str__, e logs acidentais.
    Implementa __eq__ e __hash__ para permitir comparações e uso em sets/dicts.
    
    Exemplo:
        >>> secret = SecretStr("my-api-key-123")
        >>> print(secret)
        ***
        >>> secret.get_secret_value()
        'my-api-key-123'
    """
    
    __slots__ = ('_value',)
    
    def __init__(self, value: str) -> None:
        self._value = value

    def __str__(self) -> str:
        return "***"

    def __repr__(self) -> str:
        return "SecretStr('***')"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, SecretStr):
            return self.get_secret_value() == other.get_secret_value()
        if isinstance(other, str):
            return self._value == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._value)

    def get_secret_value(self) -> str:
        """Acesso explícito ao valor real do segredo."""
        return self._value


class Settings:
    """
    Gerenciamento centralizado de configurações da aplicação.
    
    Carrega variáveis de ambiente com validação eager e proteção de secrets.
    Implementa singleton pattern via @lru_cache para garantir instância única.
    
    Variáveis Necessárias:
        ENDPOINT: URL do Azure Document Intelligence (https://...)
        SUBSCRIPTION_KEY: Chave de API do Azure AI (32+ chars)
        AZURE_STORAGE_CONNECTION_STRING: Connection string do Blob Storage
        CONTAINER_NAME: Nome do container no Blob Storage (lowercase)
    
    Variáveis Opcionais:
        ENVIRONMENT: Ambiente de execução (dev/prod) - default: dev
    
    Exemplo:
        >>> from utils.config import get_config
        >>> config = get_config()
        >>> print(config.endpoint)
        'https://myaccount.cognitiveservices.azure.com/'
        >>> print(config.subscription_key)
        SecretStr('***')
    
    Raises:
        RuntimeError: Se variáveis obrigatórias estiverem ausentes/inválidas
    """

    def __init__(self) -> None:
        # Só carrega dotenv se NÃO estivermos em produção, e se o arquivo existir
        if os.getenv("ENVIRONMENT", "dev").lower() not in ("prod", "production"):
            try:
                from dotenv import load_dotenv
                load_dotenv(override=False)
            except ImportError:
                logger.warning("python-dotenv não instalado. Variáveis de ambiente devem ser injetadas manualmente.")

        # Carregamento explícito com tipagem correta
        self._endpoint: str = (os.getenv("ENDPOINT") or "").strip()
        self._subscription_key: SecretStr = SecretStr((os.getenv("SUBSCRIPTION_KEY") or "").strip())
        self._azure_storage_connection_string: SecretStr = SecretStr((os.getenv("AZURE_STORAGE_CONNECTION_STRING") or "").strip())
        self._container_name: str = (os.getenv("CONTAINER_NAME") or "").strip()

        self._validate()

    # Propriedades explícitas (Snake Case) - Preferencial
    @property
    def endpoint(self) -> str:
        return self._endpoint

    @property
    def subscription_key(self) -> SecretStr:
        return self._subscription_key

    @property
    def azure_storage_connection_string(self) -> SecretStr:
        return self._azure_storage_connection_string

    @property
    def container_name(self) -> str:
        return self._container_name

    # Propriedades explícitas (Legacy Uppercase) - Compatibilidade segura
    @property
    def ENDPOINT(self) -> str:
        return self.endpoint

    @property
    def SUBSCRIPTION_KEY(self) -> SecretStr:
        return self.subscription_key

    @property
    def AZURE_STORAGE_CONNECTION_STRING(self) -> SecretStr:
        return self.azure_storage_connection_string

    @property
    def CONTAINER_NAME(self) -> str:
        return self.container_name

    def __repr__(self) -> str:
        return f"Settings(endpoint='{self.endpoint}', container_name='{self.container_name}', secrets=***)"

    def debug_info(self) -> dict[str, Any]:
        """
        Retorna informações de debug SEM expor secrets.
        
        Útil para logs de inicialização e troubleshooting.
        """
        return {
            "endpoint": self.endpoint,
            "container_name": self.container_name,
            "subscription_key_length": len(self.subscription_key.get_secret_value()),
            "connection_string_configured": bool(self.azure_storage_connection_string.get_secret_value()),
            "environment": os.getenv("ENVIRONMENT", "dev"),
        }

    def _validate(self) -> None:
        """
        Valida se as variáveis essenciais estão presentes e no formato correto.
        
        Raises:
            RuntimeError: Se variáveis obrigatórias estiverem ausentes ou inválidas
        """
        missing = []
        invalid = []
        
        # Validação de presença e formato do ENDPOINT
        if not self.endpoint:
            missing.append("ENDPOINT")
        elif not self.endpoint.startswith("https://"):
            invalid.append("ENDPOINT (deve começar com https://)")
        
        # Validação de presença e tamanho da SUBSCRIPTION_KEY
        if not self.subscription_key.get_secret_value():
            missing.append("SUBSCRIPTION_KEY")
        elif len(self.subscription_key.get_secret_value()) < 32:
            invalid.append("SUBSCRIPTION_KEY (muito curta, mínimo 32 caracteres)")
        
        # Validação de presença e formato da CONNECTION_STRING
        if not self.azure_storage_connection_string.get_secret_value():
            missing.append("AZURE_STORAGE_CONNECTION_STRING")
        elif "AccountName=" not in self.azure_storage_connection_string.get_secret_value():
            invalid.append("AZURE_STORAGE_CONNECTION_STRING (formato inválido, deve conter 'AccountName=')")
        
        # Validação de presença e formato do CONTAINER_NAME
        if not self.container_name:
            missing.append("CONTAINER_NAME")
        elif not re.match(r'^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])?$', self.container_name):
            invalid.append("CONTAINER_NAME (formato inválido: use apenas lowercase, números e hífens)")
        
        # Montagem da mensagem de erro
        errors = []
        if missing:
            errors.append("❌ Variáveis ausentes: " + ", ".join(missing))
        if invalid:
            errors.append("⚠️ Variáveis inválidas: " + ", ".join(invalid))
        
        if errors:
            raise RuntimeError(
                "\n".join(errors) + 
                "\n\n💡 Dica: Verifique o arquivo .env (use .env.example como base)."
            )


@lru_cache(maxsize=1)
def get_config() -> Settings:
    """
    Retorna uma instância única (cached) das configurações.
    
    Implementa singleton pattern para garantir que a validação
    ocorra apenas uma vez durante a vida da aplicação.
    
    Returns:
        Settings: Instância única das configurações validadas
    """
    return Settings()


# Lazy Proxy para manter compatibilidade de import sem carregar config na hora
class _LazyConfig:
    """Proxy para acesso lazy às configurações."""
    
    def __getattr__(self, name: str) -> Any:
        return getattr(get_config(), name)


Config = _LazyConfig()