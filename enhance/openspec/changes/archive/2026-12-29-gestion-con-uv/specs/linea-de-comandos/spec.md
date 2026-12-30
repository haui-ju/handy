# Spec Delta

## ADDED Requirements

### Requirement: Arranque sin dependencias de Python
Si el punto de entrada se ejecuta con un Python que no tiene las dependencias del proyecto, el sistema SHALL terminar con un mensaje en español de una o dos líneas que indique ejecutar `uv run enhance.py ...` (o `./install.sh` si el entorno no existe), con código de salida 3 y sin traceback.

#### Scenario: python3 del sistema sin rich
- **WHEN** el usuario ejecuta `python3 enhance.py <input> <output>` con un Python sin `rich`
- **THEN** ve el mensaje que sugiere `uv run enhance.py <input> <output>`, no ve un traceback y el código de salida es 3

#### Scenario: Con uv
- **WHEN** el usuario ejecuta `uv run enhance.py --help`
- **THEN** se muestra la ayuda normal del CLI
