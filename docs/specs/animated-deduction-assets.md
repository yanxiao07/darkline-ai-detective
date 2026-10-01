# 多级联想原创素材

2026-09-30 通过内置 ImageGen（`image_gen.imagegen`）各生成一张，使用原始 PNG，无透明背景。装饰图不承载线索、答案或案件文字。应用中的标题、按钮与推理内容均由正常页面组件绘制。

| 素材 | 路径 | 原图尺寸 | 大小 | 使用处 |
| --- | --- | --- | --- | --- |
| 墨色档案桌 | `client/public/assets/evidence/inference-desk-v1.png` | 1536 × 1024 | 2,858,065 bytes | `.deduction-stage` 背景，叠加墨色遮罩保证阅读 |
| 铜版档案插画 | `client/public/assets/archive/darkline-bookplate-v1.png` | 1024 × 1536 | 2,998,256 bytes | 大厅首屏装饰，与米纸/蓝墨/黄铜配色共用 |

原始生成文件（本地追溯）：

- `C:/Users/筵筱/.codex/generated_images/01a0f2e3-b996-78c1-b6b3-8b3b42cd07a2/exec-91c6a5f0-ab4a-4edc-95b7-ce72293a0b9a.png`
- `C:/Users/筵筱/.codex/generated_images/01a0f2e3-b996-78c1-b6b3-8b3b42cd07a2/exec-58166236-7d0f-4b8b-af10-9d2ab8c3bc58.png`

## 最终提示词：墨色档案桌

```text
Use case: stylized-concept. Asset type: decorative backdrop for the inference workspace in the Chinese detective game 暗线 Darkline. Create an original, cinematic, landscape 1536x1024 still-life illustration of a deserted detective archive desk, viewed from directly overhead. Matte near-black blue-green ink background, worn charcoal paper, faint scratched drafting lines, very muted antique brass and a restrained thin dark crimson thread loosely crossing the composition at the edges, a few pale old paper corners and binder clips partially visible along the far edges. Large central 70 percent of image almost empty, softly textured and very dark, so legible interface cards can sit over it. Analog film grain, subtle archival gravure quality, serious quiet investigation mood, realistic materials, subdued contrast. No people, no faces, no case-specific clues, no evidence labels, no words or letters, no numbers, no legible markings, no logos, no watermark, no glowing neon, no particle effects. This is only decorative art and must not suggest a specific case solution.
```

## 最终提示词：铜版档案插画

```text
Use case: stylized-concept. Asset type: original decorative bookplate illustration for an existing Chinese detective game's cream paper archive lobby. Portrait 1024x1536 composition. A finely engraved copperplate etching of an open archival dossier, a small magnifying glass resting over blank document pages, a thin dark red thread passing between two brass paper fasteners, and soft geometric shadows. Antique investigation equipment only, no people, no evidence content. Finely crosshatched blue-black ink with subdued ochre accents on warm ivory aged paper, elegant old library and scientific engraving aesthetic, restrained, grounded, mysterious. Wide generous blank paper margins around a central still life in lower middle; suitable as a small editorial engraving on an archive page, beautiful intricate linework readable when small, paper background #f7f1e3. No readable text, letters, numbers, logos, case names, photographs, fingerprints, weapons, gore, watermark, neon or glow. Original artwork, do not copy any existing game artwork.
```

## 接入验证

实际检查两张生成图与页面截图；生成图没有可读文字、人物或特定案件答案。大厅首屏仍使用原排版，图像 `object-position: 50% 66%`；舞台中央保持暗色留白，用实际 SVG 红线与纸卡做联想动画。390/768/1440px 浏览器验证图片成功加载、页面无横向溢出、推理文字与按钮可读。减少动画设置只影响交互动画，背景图静止。

原图合计约 5.85 MB，不计入 JS 包体；未来静态分发可单独评估 WebP/AVIF 版本，保留原 PNG 作为素材源。
