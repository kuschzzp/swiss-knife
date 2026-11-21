# 依墨品牌素材

本目录仅保存站点标志、固定认证背景和默认头像，不保存灵感案例。首页「从灵感开始」随机读取真实可见目录；没有素材时显示空态。已删除静态起步图片及对应提示词。

| 文件                  | 用途                                   |
| --------------------- | -------------------------------------- |
| `yimo-mark.png`       | 浏览器图标及触屏图标                   |
| `yimo-mark.webp`      | 共享 BrandLogo，透明墨滴 Y 标志        |
| `yimo-login.webp`     | 登录、注册、管理员登录的固定背景       |
| `default-avatar.webp` | 未设置头像或头像加载失败时的圆形裁切图 |

以上图片使用内置 image_gen 生成，再编码为 PNG / WebP。默认头像为带简单表情的拟人小墨团，不代表真实用户。用户上传头像保存在后端私人媒体目录，不写入本目录。

## 生成提示词归档

标志按用户选定的第一套「墨滴留白」生成：单一墨黑圆润墨滴，内部粗圆角 Y 形透明留白，无字、无阴影、无外框。

### 固定登录图

```text
Use case: photorealistic-natural. Asset type: finished standalone full-bleed photographic landscape image for a portrait login hero, approximately 1024x1536 pixels (2:3 portrait). Reference image is composition and color guidance ONLY: reproduce the scenery in its LEFT 55 percent, without any of the interface. Create an independent photographic original, not a screenshot crop. Scene: magnificent jagged alpine snow-covered mountain range above a clear teal turquoise lake, rich deep blue-green water, forested shore, wisps of soft mist above remote evergreen trees and the lake. Warm golden sunset lights the upper snowy peaks and a few blush clouds against a muted blue sky. A charming red-orange vintage passenger train curves toward the viewer along railway tracks hugging the rocky right lakeshore, entirely visible in the lower right third. Composition: tallest mountain peak in upper third, lake occupying left and central parts, train at lower right third, generous naturally darker deep teal water at bottom left for later overlay text. Complete continuous scenery from sky through foreground, no bottom fade, no artificial overlay, no vignette. Sophisticated cinematic travel photography with realistic textures, restrained dramatic golden light, mature teal and warm gold palette, crisp mountains and train, convincing atmospheric depth. No text whatsoever, no typography, no logos, no watermarks, no UI, no buttons, no borders, no panels, no graphic elements. The entire canvas is only the photographic scene.
```

### 默认头像

2026-11-22 更新为「小墨团」：圆润墨黑主体、暖白眼睛与微笑、浅湖绿背景。主体完整保留在中央圆形安全区域，小尺寸时也能辨认表情；不再使用灰色人像。

```text
Use case: stylized-concept. Create ONE polished original default account avatar artwork for YIMO, a calm Chinese AI image creation studio with an ink-black and pale lake-green visual identity. Square 1:1 full-bleed image. Subject: a single charming little ink-creature, a soft rounded ink-black pebble with a gently irregular organic ink-drop silhouette, sitting centered. Its entire compact body is also its head, no human torso, no arms, no legs, no accessories. Give it two small well-spaced warm ivory oval eyes and a tiny subtle curved smile; an approachable, quietly curious expression that remains readable at 32 pixels. The eyes look straight at the viewer, clean simple shapes. Refined contemporary editorial character design, restrained and sophisticated rather than babyish. Smooth matte dark charcoal-black material (#182528) with extremely subtle soft dimensional shading, a broad unobtrusive muted teal highlight; no shiny plastic. The single character occupies about 65 percent of the canvas width, centered with generous even breathing room; its complete silhouette stays inside the central circle for a circular avatar crop. Background: uniform very pale misty lake-green (#EAF0EC), filling all corners, with only a very soft short contact shadow immediately beneath the character. Clear contrast and a strong memorable silhouette. Large simple shapes, minimal detail, beautiful balanced negative space. Only this single artwork, no layout, no multiple options, no collage, no embedded circular badge, no frame, no border, no typography, no letters, no logo, no watermark, no human face, no long neck, no shoulders, no robot, no headset, no sparkles, no busy scenery.
```

使用内置 image_gen 生成，完整画面等比缩放为 512×512 WebP（质量 90），不裁切主体。前后台与个人中心沿用 UserAvatar 的圆形裁切及原有默认图片地址。
