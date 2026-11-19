class ProductImportError(Exception):
    """Базовое исключение импорта товаров."""


class InvalidYamlError(ProductImportError):
    """YAML не парсится или не соответствует ожидаемой структуре."""


class ImportValidationError(ProductImportError):
    """Данные в YAML не прошли валидацию."""