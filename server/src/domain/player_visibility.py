"""Project site records without publishing deduction results as source evidence."""
from src.models.case import Case, SimulatedSite, SiteContentBlock


def player_site(case: Case, site: SimulatedSite) -> SimulatedSite:
    inferred_ids = {clue.id for clue in case.clues if clue.tier >= 2}
    hidden = [block for block in site.content_blocks if inferred_ids.intersection(block.linked_clue_ids)]
    if not hidden:
        return site
    blocks = [block for block in site.content_blocks if not inferred_ids.intersection(block.linked_clue_ids)]
    visible_ids = {clue_id for block in blocks for clue_id in block.linked_clue_ids}
    removed_ids = {clue_id for block in hidden for clue_id in block.linked_clue_ids}
    # Older generators sometimes combined a base record with its inferred result.
    # Preserve the base fact as an explicit archive record, never the inferred prose.
    for clue in case.clues:
        if clue.tier < 2 and clue.site_type == site.site_type and clue.id in removed_ids - visible_ids:
            blocks.append(SiteContentBlock(
                id=f"legacy-source-{clue.id}", block_type="noise", title=clue.title,
                raw_content=clue.description, linked_clue_ids=[clue.id],
                metadata={"source": "旧案卷基础记录", "archived": "true"},
            ))
    return site.model_copy(update={"content_blocks": blocks})
