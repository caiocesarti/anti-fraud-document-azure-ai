import os
import pytest
from unittest.mock import patch
from utils.config import SecretStr, Settings, get_config

def test_secret_str_protection():
    """Testa se o segredo está realmente protegido contra vazamentos acidentais."""
    value = "super-secret-123"
    secret = SecretStr(value)
    
    # Proteção em visualização
    assert str(secret) == "***"
    assert repr(secret) == "SecretStr('***')"
    
    # Acesso explícito
    assert secret.get_secret_value() == value
    
    # Comparação e Hash
    assert secret == SecretStr(value)
    assert secret == value
    assert hash(secret) == hash(value)

def test_settings_validation_failure():
    """Testa se a configuração falha corretamente quando variáveis estão ausentes."""
    # Remove as variáveis do ambiente e força prod para não carregar .env local
    with patch.dict(os.environ, {"ENVIRONMENT": "prod"}, clear=True):
        with pytest.raises(RuntimeError) as exc_info:
            Settings()
        
        err_msg = str(exc_info.value)
        assert "Variáveis ausentes" in err_msg
        assert "ENDPOINT" in err_msg

def test_settings_invalid_formats():
    """Testa validação de formatos inválidos (URL, Key, Container)."""
    invalid_env = {
        "ENDPOINT": "http://inseguro.com", # Deve ser https
        "SUBSCRIPTION_KEY": "curta",      # < 32 chars
        "AZURE_STORAGE_CONNECTION_STRING": "sem-account-name",
        "CONTAINER_NAME": "Upper_Case_Inválido"
    }
    
    with patch.dict(os.environ, invalid_env, clear=True):
        with pytest.raises(RuntimeError) as exc_info:
            Settings()
        
        err_msg = str(exc_info.value)
        assert "deve começar com https://" in err_msg
        assert "muito curta" in err_msg
        assert "formato inválido" in err_msg

def test_settings_success_and_properties():
    """Testa carregamento bem-sucedido e acesso via propriedades (Snake e Upper)."""
    valid_env = {
        "ENDPOINT": "https://cognitiveservices.azure.com/",
        "SUBSCRIPTION_KEY": "1" * 32,
        "AZURE_STORAGE_CONNECTION_STRING": "DefaultEndpointsProtocol=https;AccountName=test;AccountKey=key;EndpointSuffix=core.windows.net",
        "CONTAINER_NAME": "valid-container-123"
    }
    
    with patch.dict(os.environ, valid_env, clear=True):
        get_config.cache_clear()
        settings = Settings()
        
        # Propriedades Snake Case
        assert settings.endpoint == valid_env["ENDPOINT"]
        assert settings.container_name == valid_env["CONTAINER_NAME"]
        
        # Propriedades Uppercase (Legacy/Compatibility)
        assert settings.ENDPOINT == settings.endpoint
        assert settings.SUBSCRIPTION_KEY == settings.subscription_key
        
        # Debug Info
        info = settings.debug_info()
        assert info["endpoint"] == settings.endpoint
        assert info["subscription_key_length"] == 32
        assert "environment" in info

def test_settings_repr_is_safe():
    """Garante que o repr da Settings não vaza segredos."""
    valid_env = {
        "ENDPOINT": "https://test.com",
        "SUBSCRIPTION_KEY": "A" * 32, # 32 chars
        "AZURE_STORAGE_CONNECTION_STRING": "AccountName=test;AccountKey=key",
        "CONTAINER_NAME": "test"
    }
    with patch.dict(os.environ, valid_env, clear=True):
        get_config.cache_clear()
        settings = Settings()
        repr_str = repr(settings)
        assert "secret-key" not in repr_str
        assert "***" in repr_str
