# 教程预置图片 v2：生成来源与复用提示词

日期：2026-10-20。工具：**内置 `image_gen.imagegen`**，模式：逐图生成写实位图，无透明背景。未使用已配置的远程图片接口，未用代码伪造照片。

最终发行资产：`server/seed/images/tutorial_001/`。运行副本：`server/data/images/tutorial_001/`。十张均先生成、逐张查看，再固化到教程 URL；不在玩家开案时生成。下面是用于维护和复用的统一约束与逐图提示词整理，非服务商内部请求日志。

## 统一约束

Photorealistic photographs for a fictional Chinese detective game, natural lens and lighting, ordinary lived-in Beijing neighborhood cafe, grey brick walls, dark green window frames, brass pendant lamps, walnut counter. Keep architecture, props, season and time consistent. No dramatic suspect framing, no villain styling, no blood, no culprit or theft action shown, no arrows or evidence labels, no watermark. Documentary quality, plausible materials and spatial proportions. Photographs provide observations, never the game's final deduction. All people and locations are fictional.

| 文件 | 逐图内容与约束 |
| --- | --- |
| `scene_cafe_v2.png` | 案发后室内调查照片，灰砖、绿窗、黄铜灯和胡桃木柜台；柜台宽大抽屉被打开，内部为空，黄铜锁孔旁有新木裂，浅色供电线留在柜台；无电脑、无人、无作案画面。 |
| `portrait_wang_v2.png` | 45岁中国男性店主，偏瘦，短发略有灰色，炭灰毛衣，自然中性神情，咖啡馆背景，普通人物照片；不以表情暗示嫌疑。 |
| `portrait_li_v2.png` | 22岁中国女性店员，低马尾，灰蓝上衣与浅色围裙，自然中性神情，咖啡馆背景；避免戏剧化焦虑或罪犯式构图。 |
| `portrait_zhang_v2.png` | 35岁中国男性，海军蓝休闲外套，自然中性神情，咖啡馆背景，和另两人使用同等普通肖像风格；不做反派外观。 |
| `moments_coffee_bag_v2.png` | 普通朋友圈随手拍，白色拿铁杯，画面边缘只露出封闭深色电脑包，背景为同一咖啡馆；绝不展示包内物品，不嵌入时间、定位或人物身份结论。 |
| `evidence_drawer_v2.png` | 案发后同一胡桃木大抽屉与黄铜锁孔近照，新木裂、空抽屉、断开的浅色供电线；无拿走者、无电脑。 |
| `delivery_before_v2.png` | 案发前一天送货照片，咖啡豆袋、朴素纸箱、同一柜台；抽屉关闭且锁旁没有新损坏。 |
| `cafe_exterior_v2.png` | 案发前街景，灰砖、深绿色窗框与门面，店名“星光咖啡馆”，正常日光，无嫌疑人或警戒场面。 |
| `alley_before_v2.png` | 案发前后巷，狭窄灰砖巷道、关闭的旧绿色服务门，只有陈旧使用痕迹，无新破坏、无入侵者。 |
| `news_exterior_v2.png` | 次日上午同一咖啡馆门面，白蓝车辆停在画面远左侧，普通社区新闻摄影；不展示抓捕、嫌疑人或已破案标语。 |

## 观察边界与清理

- 封闭包不证明装过电脑；照片发布时间不等于拍摄时间或人物在场证明。
- 抽屉图证明可见损坏和空置，不提供作案者身份或具体工具。案发前图不能带有案发后的新木裂。
- 原设备序列号、授权、交易卖家、订单、验机和银行结算以可阅读记录为准，不依赖 AI 生成图片里的小字。
- 原十张教程旧图在扫描其他案卷引用为空后，seed 与 runtime 共二十个文件副本归档于忽略目录 `.local/archives/tutorial-images-v1-2026-10-20/`，然后逐文件移除。未清理其他案件、存档或发行包。
- 发行种子测试检查十个引用均可恢复；浏览器测试在调查前请求全部十张 PNG，并验证进入教程直接显示现场图、无需生图请求。
