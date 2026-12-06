"""Registry: tipo interlude → função geradora."""
from typing import Callable

from .components import (
    headline_reveal,
    stat_reveal,
    quote_hero,
    shards_grid,
    headline_stack,
    ruler_scrub,
    map_hop,
    speech_bubbles,
    motion_elements,
)

INTERLUDE_GENERATORS: dict[str, Callable] = {
    # v2 types (interludes)
    "stat-counter@1": stat_reveal.generate,
    "quote-torn@1": quote_hero.generate,
    "photo-collage@1": shards_grid.generate,
    "headline-stack@1": headline_stack.generate,
    "timeline-ruler@1": ruler_scrub.generate,
    # v1 types (interludes)
    "title-slam@1": headline_reveal.generate,
    "map-hop@1": map_hop.generate,
    "speech-bubbles@1": speech_bubbles.generate,
    # motion elements (individual)
    "paper-tear": motion_elements.generate_paper_tear,
    "rescue-letters": motion_elements.generate_rescue_letters,
    "stamp": motion_elements.generate_stamp,
    "halftone-sun": motion_elements.generate_halftone_sun,
    "ink-underline": motion_elements.generate_ink_underline,
    "squiggle": motion_elements.generate_squiggle,
    "ink-arrow": motion_elements.generate_ink_arrow,
    "halftone-shape": motion_elements.generate_halftone_shape,
    "gravity-pile": motion_elements.generate_gravity_pile,
    "counter": motion_elements.generate_counter,
    "stat-reveal": motion_elements.generate_stat_reveal,
    "quote-hero": motion_elements.generate_quote_hero,
    "shards-to-grid": motion_elements.generate_shards_to_grid,
    "up-close": motion_elements.generate_up_close,
    "headline-stack-remocn": motion_elements.generate_headline_stack_remocn,
    "ruler-scrub-remocn": motion_elements.generate_ruler_scrub_remocn,
    "pitch-over": motion_elements.generate_pitch_over,
    "headline-reveal": motion_elements.generate_headline_reveal,
    "dot-map": motion_elements.generate_dot_map,
    "handwrite": motion_elements.generate_handwrite,
    "paper-wobble": motion_elements.generate_paper_wobble,
    "backdrop": motion_elements.generate_backdrop,
    "carry-count": motion_elements.generate_carry_count,
    "live-ticker": motion_elements.generate_live_ticker,
    "venn-merge": motion_elements.generate_venn_merge,
    "card": motion_elements.generate_card,
    "badge": motion_elements.generate_badge,
    "ransom-note": motion_elements.generate_ransom_note,
    "torn-paper": motion_elements.generate_torn_paper,
    "tape": motion_elements.generate_tape,
}

def get_generator(interlude_type: str) -> Callable | None:
    """Retorna a função geradora para um tipo de interlúdio, ou None se não encontrado."""
    return INTERLUDE_GENERATORS.get(interlude_type)


def list_generators() -> list[str]:
    """Lista todos os tipos de interlúdio disponíveis."""
    return sorted(INTERLUDE_GENERATORS.keys())