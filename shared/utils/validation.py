"""
Utility per validazione configurazioni e environment variables
"""
import os
from typing import Dict, List, Optional
import structlog

logger = structlog.get_logger()


class ValidationError(Exception):
    """Eccezione per errori di validazione"""
    pass


def validate_env_vars(required_vars: List[str]) -> Dict[str, str]:
    """
    Valida che tutte le variabili d'ambiente richieste siano presenti

    Args:
        required_vars: Lista di nomi di variabili richieste

    Returns:
        Dictionary con le variabili trovate

    Raises:
        ValidationError: Se mancano variabili richieste
    """
    missing_vars = []
    env_values = {}

    for var in required_vars:
        value = os.getenv(var)
        if value is None:
            missing_vars.append(var)
        else:
            env_values[var] = value

    if missing_vars:
        error_msg = f"Missing required environment variables: {', '.join(missing_vars)}"
        logger.error("env_validation_failed", missing_vars=missing_vars)
        raise ValidationError(error_msg)

    logger.info("env_validation_success", validated_vars=len(env_values))
    return env_values


def validate_config(config_dict: Dict, required_fields: List[str]) -> None:
    """
    Valida che un dizionario di configurazione contenga tutti i campi richiesti

    Args:
        config_dict: Dizionario da validare
        required_fields: Lista di chiavi richieste

    Raises:
        ValidationError: Se mancano campi richiesti
    """
    missing_fields = []

    for field in required_fields:
        if field not in config_dict or config_dict[field] is None:
            missing_fields.append(field)

    if missing_fields:
        error_msg = f"Missing required config fields: {', '.join(missing_fields)}"
        logger.error("config_validation_failed", missing_fields=missing_fields)
        raise ValidationError(error_msg)

    logger.info("config_validation_success", validated_fields=len(required_fields))


def validate_port(port: Optional[int], service_name: str = "service") -> int:
    """
    Valida che una porta sia nel range valido

    Args:
        port: Numero di porta da validare
        service_name: Nome del servizio (per logging)

    Returns:
        Porta validata

    Raises:
        ValidationError: Se la porta non è valida
    """
    if port is None:
        raise ValidationError(f"Port for {service_name} cannot be None")

    if not isinstance(port, int):
        raise ValidationError(f"Port for {service_name} must be an integer")

    if port < 1024 or port > 65535:
        raise ValidationError(
            f"Port for {service_name} must be between 1024 and 65535, got {port}"
        )

    return port


def validate_url(url: Optional[str], service_name: str = "service") -> str:
    """
    Valida che un URL sia formattato correttamente

    Args:
        url: URL da validare
        service_name: Nome del servizio (per logging)

    Returns:
        URL validato

    Raises:
        ValidationError: Se l'URL non è valido
    """
    if not url:
        raise ValidationError(f"URL for {service_name} cannot be empty")

    if not url.startswith(("http://", "https://")):
        raise ValidationError(
            f"URL for {service_name} must start with http:// or https://, got {url}"
        )

    return url
