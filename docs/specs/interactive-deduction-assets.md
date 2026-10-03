# 关联桌素材与代码动画

日期：2026-10-03。使用内置 ImageGen 生成，无运行时生图调用。

## 原创背景

- 项目路径：`client/public/assets/evidence/association-desk-v2.png`。
- 1536 × 1024 PNG，灯光、皮革、木边与外围档案构成一个连续的桌面。
- 正中留白供代码绘制证据、线头、关联点与判断。图片不含案件文字、答案或可点击假证据。
- 已检查构图和材质；场景内实机检查桌面可见，素材加载失败仍有墨蓝底色。

最终生成提示词：

```text
Use case: stylized-concept. Asset type: original background plate for an interactive deduction desk in the Chinese detective game Darkline. Wide landscape 3:2 composition. Near-overhead cinematic view of a dark blue-black worn investigator's leather writing desk with subtle wood border, at night in an archive room. A cropped antique brass desk lamp at the extreme upper left casts a soft warm diagonal pool across the desk, the very edge of a closed unmarked cream dossier bottom left, a loosely wound dark red thread spool near the extreme upper right, subtle weathered leather and fine dust texture. CENTRAL 75 PERCENT MUST BE EMPTY unobstructed blue-black leather for separate interactive evidence cards and animated red threads rendered by game code. Restrained painterly realism, tactile high quality materials, archival Chinese mystery mood, midnight ink blue #14232b, warm parchment #eee2c7, tarnished brass #b89963, muted oxblood red. Clear enough to see material, no black void. Single coherent environment, no grid, no panels, no montage. No people, no writing, no letters, no numbers, no logos, no UI, no evidence photos, no cards in the central area, no glowing sci-fi elements. Background art only, not a screenshot or a website.
```

## 动画如何工作

背景图是静态美术底板。Pointer Events 驱动线头，SVG 二次曲线按指针位置实时弯曲；ResizeObserver 将线头的实际位置投影到 SVG 坐标。点击或拖入中央即接入，可撤回。背景有随鼠标的克制视差，纸页聚焦时抬起、扶正，桌面压暗。

验证等待时中央环线持续转动；只有真实 API 命中，红线和中央印记才确认，结论用墨迹显影出现。没有计时器伪造成功，也不延迟请求结果以等待动画。暂停与减少动画保留全部可读内容和操作。

预览截图：`docs/screenshots/20-interactive-deduction.png`、`21-interactive-deduction-mobile.png`、`22-thread-drag.png`。实机录屏：`docs/screenshots/23-interactive-deduction.webm`，并非生成视频。

在 `client` 中执行 `$env:CAPTURE_DEDUCTION = '1'; npx playwright test tests/e2e/deduction.spec.ts -g 'dragging a thread'` 可记录实际交互视频；不设置时正常回归不录视频。
