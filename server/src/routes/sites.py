"""Virtual site content serving API."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.engine import get_db
from src.domain.player_visibility import player_clue
from src.services.case_service import case_service
from src.services.investigation_service import investigation_service
from src.services.site_service import site_service
from src.models.case import SiteType

router = APIRouter(prefix="/api/sites", tags=["sites"])


@router.get("/{inv_id}/{site_type}")
async def get_site_content(inv_id: str, site_type: str, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    try:
        st = SiteType(site_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown site type: {site_type}")

    content = await site_service.get_site_content(case, st)
    await investigation_service.add_visited_site(db, inv_id, f"{site_type}")

    # Mark which clues have been discovered
    discovered = set(inv.discovered_clue_ids)
    content["discovered_clue_ids"] = list(discovered)

    # Add clue metadata for frontend
    clue_map = {c.id: {"title": c.title, "difficulty": c.difficulty_to_find, "tags": player_clue(c)["tags"]}
                for c in case.clues if c.tier < 2 and c.site_type == st}
    content["clue_metadata"] = clue_map

    return content


@router.post("/{inv_id}/{site_type}/search")
async def search_site(inv_id: str, site_type: str, query: str, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    try:
        st = SiteType(site_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown site type: {site_type}")

    results = await site_service.search_site(case, st, query)
    return {"results": results, "query": query}


@router.get("/{inv_id}/{site_type}/{content_id}")
async def get_site_block(inv_id: str, site_type: str, content_id: str, db: AsyncSession = Depends(get_db)):
    inv = await investigation_service.get(db, inv_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    case = await case_service.get_case(inv.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    try:
        st = SiteType(site_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Unknown site type: {site_type}")

    site = await site_service.get_site(case, st)
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")

    for block in site.content_blocks:
        if block.id == content_id:
            return {"block": block.model_dump(),
                    "discovered_clue_ids": inv.discovered_clue_ids}

    raise HTTPException(status_code=404, detail="Content block not found")
