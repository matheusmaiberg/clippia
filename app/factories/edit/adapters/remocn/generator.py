"""Core generator: template → .tsx com props tipadas."""
from __future__ import annotations

from pathlib import Path
from typing import Any
from string import Template


class RemocnGenerator:
    """Gera componentes Remotion (.tsx) a partir de templates com string.Template ($var syntax)."""

    def __init__(self, templates_dir: Path):
        self.templates_dir = templates_dir

    @staticmethod
    def format_props_for_tsx(props: dict[str, Any]) -> dict[str, str]:
        """Formata props para uso em template TypeScript: strings com aspas, números/bools sem aspas."""
        formatted = {}
        for k, v in props.items():
            if isinstance(v, str):
                # Escape aspas no valor
                escaped = v.replace('"', '\\"')
                formatted[k] = f'"{escaped}"'
            elif isinstance(v, bool):
                formatted[k] = "true" if v else "false"
            elif v is None:
                formatted[k] = "undefined"
            else:
                # numbers, lists, dicts - converter para string (JS/TS syntax)
                formatted[k] = str(v)
        return formatted

    def render(self, template_name: str, props: dict[str, Any], output_path: Path) -> None:
        """Renderiza template de arquivo para arquivo .tsx."""
        template_path = self.templates_dir / template_name
        template_str = template_path.read_text(encoding="utf-8")
        formatted_props = self.format_props_for_tsx(props)
        content = Template(template_str).safe_substitute(formatted_props)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")

    def render_string(self, template_str: str, props: dict[str, Any]) -> str:
        """Renderiza template string para string."""
        formatted_props = self.format_props_for_tsx(props)
        return Template(template_str).safe_substitute(formatted_props)

    def render_string_to_file(self, template_str: str, props: dict[str, Any], output_path: Path) -> None:
        """Renderiza template string para arquivo .tsx."""
        formatted_props = self.format_props_for_tsx(props)
        content = Template(template_str).safe_substitute(formatted_props)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")


# Instância padrão para uso nos componentes
DEFAULT_TEMPLATES_DIR = Path(__file__).parent / "templates"
DEFAULT_GENERATOR = RemocnGenerator(DEFAULT_TEMPLATES_DIR)