"""
虚拟网站内容服务
=================

负责从案件数据中提取虚拟网站的内容并暴露给前端。
每个案件包含多个 SimulatedSite 对象，对应不同类型的网站（邮箱/微信/微博等）。

核心方法:
- get_site_content: 返回网站的完整内容块 + 可发现线索列表
- search_site:     在指定网站内进行关键词搜索
"""
from src.models.case import Case, SimulatedSite, SiteType
from src.domain.player_visibility import player_site


class SiteService:
    """虚拟网站内容服务"""

    async def get_site(self, case: Case, site_type: SiteType,
                       content_id: str | None = None) -> SimulatedSite | None:
        """从案件中获取指定类型的虚拟网站对象"""
        for site in case.sites:
            if site.site_type == site_type:
                return player_site(case, site)
        return None

    async def get_site_content(self, case: Case, site_type: SiteType) -> dict:
        """
        获取网站的完整内容供前端渲染。

        返回结构:
        {
            site_type:  网站类型标识
            site_name:  网站显示名称（如"QQ邮箱"）
            url_base:   网站 URL（如"https://mail.qq.com/"）
            content_blocks: [内容块列表，每个块包含标题、正文、元数据、关联线索ID]
            discoverable_clues: 可通过该网站发现的所有线索 ID 列表
        }
        """
        site = await self.get_site(case, site_type)
        if not site:
            return {
                "site_type": site_type.value,
                "content_blocks": [],
                "discoverable_clues": [],
            }

        # 收集该网站所有内容块关联的线索 ID
        clue_ids = set()
        for block in site.content_blocks:
            clue_ids.update(block.linked_clue_ids)

        return {
            "site_type": site_type.value,
            "site_name": site.name,
            "url_base": site.url_base,
            "content_blocks": [b.model_dump() for b in site.content_blocks],
            "discoverable_clues": list(clue_ids),
        }

    async def search_site(self, case: Case, site_type: SiteType,
                          query: str) -> list:
        """
        在指定网站内搜索内容。

        实现方式：简单关键词匹配（不区分大小写），
        匹配 content_blocks 的 title 和 raw_content。

        返回匹配到的内容块 + 其关联的线索信息。
        未来可扩展为基于 embedding 的语义搜索。
        """
        site = await self.get_site(case, site_type)
        if not site:
            return []

        results = []
        query_lower = query.lower()
        for block in site.content_blocks:
            if query_lower in block.raw_content.lower() or \
               query_lower in block.title.lower():
                linked_clues = [
                    c for c in case.clues if c.id in block.linked_clue_ids
                ]
                results.append({
                    "block": block.model_dump(),
                    "matching_clues": [
                        {
                            "id": c.id,
                            "title": c.title,
                            "difficulty": c.difficulty_to_find,
                        }
                        for c in linked_clues
                    ],
                })

        return results


# 全局服务实例
site_service = SiteService()
