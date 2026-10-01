# 雪线旅馆：原创音画资产

2026-10-01，内置 ImageGen；三张独立 1536×1024 PNG，未修改既有资产。第二、三张以第一张作为建筑材质与色彩参考，生成不同视角，不是逐帧动画或严格一致的三维场景。CSS 负责缓慢推镜与淡入淡出，雪粒子仅出现在外景。

- `client/public/assets/atmosphere/snowbound-exterior-v1.png`
- `client/public/assets/atmosphere/snowbound-corridor-v1.png`
- `client/public/assets/atmosphere/snowbound-reception-v1.png`

它们是氛围插画，不是证据来源，玩家依据文本记录推理。

## 完整提示词

### 外景
Use case: stylized-concept. Asset type: original wide establishing shot for a Chinese mystery web game called Darkline. Primary request: a restrained snowbound mountain guesthouse at night, isolated by deep snow. Scene: modest old Chinese mountain hotel, two stories, dark timber and pale plaster, a covered entryway and a warm amber lobby window, no people. A narrow road disappears into the blizzard, dark pines and fog behind. Style: cinematic painterly realism, archival grain, subtle ink-like shadow textures; low saturation blue-black, grey snow and a tiny warm brass light, matches cream paper and dark ink detective archive UI. Composition: wide 3:2 landscape, hotel occupies middle/right, foreground snowy road, legible silhouette and strong depth; no dramatic horror gimmicks. Lighting: only a few dim windows, cold diffused winter night, quiet unease, not pitch black. Constraints: no text, no logos, no watermark, no gore, no silhouettes, no hidden clue objects, no UI, no collage. Single complete landscape image.

### 走廊（参考外景图）
Use case: stylized-concept. Asset type: wide original narrative still for Darkline mystery web game. Input image 1 is ONLY a style and building-material reference, not an edit target. Generate a new interior shot of that same modest snowbound Chinese mountain guesthouse: deserted second-floor corridor, dark old timber doors on one side, frosted windows with blue-grey snowlight on the other, one dim amber wall sconce at the far end, a plain narrow faded woven rug. No people. Cinematic painterly realism and subtle archival grain, low saturation blue-black grey and muted brass, quiet isolation rather than horror. Wide 3:2 landscape, strong perspective, readable shadows not pitch black. No text, door numbers, logos, watermark, blood, silhouettes, clues, moving objects or collage. One complete scene.

### 接待处（参考外景图）
Use case: stylized-concept. Asset type: wide original narrative still for Darkline mystery web game. Input image 1 is ONLY a style and building-material reference, not an edit target. Generate a new interior shot: deserted reception counter of the same modest snowbound Chinese mountain guesthouse, old dark timber and pale plaster, unmarked cream-paper ledger and closed dark notebook on counter, small unlit desktop monitor with blank dark screen, brass shaded desk lamp, a snowy window behind and muted grey winter light. No people. Cinematic painterly realism, subtle archival grain, low saturation blue-black, cream and muted amber-brass, restrained unease. Wide 3:2 landscape, counter fills lower foreground, enough depth and calm negative space. No readable text, logos, watermark, blood, silhouettes, highlighted clue objects, UI, collage. One complete scene.

## 配乐

`client/src/services/proceduralScore.ts` 是本项目原创程序合成谱：四组缓慢和弦、稀疏音符与短混响，无外部采样。运行时生成，不需下载配乐；场景变化只调整滤波与总线增益。风声独立用滤波噪声生成。已有第三方曲目保持原署名。

`docs/audio/snowbound-score-preview.wav` 是同一程序谱通过 Chromium OfflineAudioContext 导出的 28 秒立体声试听，末尾四秒淡出。不是商业录音或真实钢琴采样，最终音色以试玩和用户反馈为准。

技术依据：[MDN Web Audio best practices](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Best_practices)、[OfflineAudioContext](https://developer.mozilla.org/en-US/docs/Web/API/OfflineAudioContext)。播放在用户手势后开启，音量与开关可控。
