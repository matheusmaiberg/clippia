"""remocn adapters: geradores de componentes Remotion (.tsx) a partir de parâmetros dos interlúdios."""
from .generator import RemocnGenerator
from .registry import get_generator, INTERLUDE_GENERATORS

__all__ = ["RemocnGenerator", "get_generator", "INTERLUDE_GENERATORS"]