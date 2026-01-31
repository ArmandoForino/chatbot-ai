"""
Parameter validator for MCP tools.
"""

from typing import Dict, Any, List, Optional
import re
import structlog

logger = structlog.get_logger()


class ParameterValidator:
    """Validates tool parameters against JSON Schema."""

    def validate_parameters(
        self,
        parameters: Dict[str, Any],
        schema: List[Dict[str, Any]],
    ) -> tuple[bool, Optional[str]]:
        """
        Validate parameters against schema.

        Args:
            parameters: Parameters to validate
            schema: Parameter schema list

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            # Check required parameters
            required_params = [p["name"] for p in schema if p.get("required", False)]
            for param_name in required_params:
                if param_name not in parameters:
                    return False, f"Missing required parameter: {param_name}"

            # Validate each parameter
            for param_schema in schema:
                param_name = param_schema["name"]

                # Skip if parameter not provided and not required
                if param_name not in parameters:
                    if not param_schema.get("required", False):
                        continue
                    else:
                        return False, f"Missing required parameter: {param_name}"

                value = parameters[param_name]
                param_type = param_schema["type"]

                # Validate type
                is_valid, error = self._validate_type(value, param_type, param_schema)
                if not is_valid:
                    return False, f"Parameter '{param_name}': {error}"

            # Check for unexpected parameters
            schema_param_names = {p["name"] for p in schema}
            unexpected = set(parameters.keys()) - schema_param_names
            if unexpected:
                logger.warning(
                    "unexpected_parameters",
                    unexpected=list(unexpected),
                    expected=list(schema_param_names),
                )

            return True, None

        except Exception as e:
            logger.error("parameter_validation_error", error=str(e))
            return False, f"Validation error: {str(e)}"

    def _validate_type(
        self, value: Any, param_type: str, schema: Dict[str, Any]
    ) -> tuple[bool, Optional[str]]:
        """
        Validate value type and constraints.

        Args:
            value: Value to validate
            param_type: Expected type
            schema: Full parameter schema

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Type validation
        if param_type == "string":
            if not isinstance(value, str):
                return False, f"Expected string, got {type(value).__name__}"

            # String constraints
            if "min_length" in schema and len(value) < schema["min_length"]:
                return False, f"String too short (min: {schema['min_length']})"

            if "max_length" in schema and len(value) > schema["max_length"]:
                return False, f"String too long (max: {schema['max_length']})"

            if "pattern" in schema:
                if not re.match(schema["pattern"], value):
                    return False, f"String does not match pattern: {schema['pattern']}"

            if "enum" in schema and value not in schema["enum"]:
                return False, f"Value must be one of: {schema['enum']}"

        elif param_type == "number":
            if not isinstance(value, (int, float)):
                return False, f"Expected number, got {type(value).__name__}"

            # Number constraints
            if "min_value" in schema and value < schema["min_value"]:
                return False, f"Number too small (min: {schema['min_value']})"

            if "max_value" in schema and value > schema["max_value"]:
                return False, f"Number too large (max: {schema['max_value']})"

        elif param_type == "integer":
            if not isinstance(value, int) or isinstance(value, bool):
                return False, f"Expected integer, got {type(value).__name__}"

            # Integer constraints
            if "min_value" in schema and value < schema["min_value"]:
                return False, f"Integer too small (min: {schema['min_value']})"

            if "max_value" in schema and value > schema["max_value"]:
                return False, f"Integer too large (max: {schema['max_value']})"

        elif param_type == "boolean":
            if not isinstance(value, bool):
                return False, f"Expected boolean, got {type(value).__name__}"

        elif param_type == "array":
            if not isinstance(value, list):
                return False, f"Expected array, got {type(value).__name__}"

            # Array constraints
            if "min_length" in schema and len(value) < schema["min_length"]:
                return False, f"Array too short (min: {schema['min_length']})"

            if "max_length" in schema and len(value) > schema["max_length"]:
                return False, f"Array too long (max: {schema['max_length']})"

            # Validate array items if schema provided
            if "items" in schema:
                items_schema = schema["items"]
                item_type = items_schema.get("type")
                if item_type:
                    for idx, item in enumerate(value):
                        is_valid, error = self._validate_type(
                            item, item_type, items_schema
                        )
                        if not is_valid:
                            return False, f"Array item {idx}: {error}"

        elif param_type == "object":
            if not isinstance(value, dict):
                return False, f"Expected object, got {type(value).__name__}"

            # Validate object properties if schema provided
            if "properties" in schema:
                properties = schema["properties"]
                for prop_name, prop_schema in properties.items():
                    if prop_name in value:
                        prop_type = prop_schema.get("type")
                        if prop_type:
                            is_valid, error = self._validate_type(
                                value[prop_name], prop_type, prop_schema
                            )
                            if not is_valid:
                                return False, f"Property '{prop_name}': {error}"

        else:
            return False, f"Unknown type: {param_type}"

        return True, None

    def apply_defaults(
        self, parameters: Dict[str, Any], schema: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Apply default values for missing optional parameters.

        Args:
            parameters: Provided parameters
            schema: Parameter schema

        Returns:
            Parameters with defaults applied
        """
        result = parameters.copy()

        for param_schema in schema:
            param_name = param_schema["name"]

            # Apply default if parameter not provided
            if param_name not in result:
                if "default" in param_schema:
                    result[param_name] = param_schema["default"]

        return result
