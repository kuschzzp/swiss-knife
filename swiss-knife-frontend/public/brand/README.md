# 依墨品牌素材

本目录仅保存站点标志、固定认证背景和默认头像，不保存灵感案例。首页「从灵感开始」随机读取真实可见目录；没有素材时显示空态。已删除静态起步图片及对应提示词。

| 文件                  | 用途                                   |
| --------------------- | -------------------------------------- |
| `yimo-mark.png`       | 浏览器图标及触屏图标                   |
| `yimo-mark.webp`      | 共享 BrandLogo，透明墨滴 Y 标志        |
| `yimo-login.webp`     | 登录、注册、管理员登录的固定背景       |
| `default-avatar.webp` | 未设置头像或头像加载失败时的圆形裁切图 |

以上图片使用内置 image_gen 生成，再编码为 PNG / WebP。默认头像为抽象中性人物，不代表真实用户。用户上传头像保存在后端私人媒体目录，不写入本目录。

## 生成提示词归档

标志按用户选定的第一套「墨滴留白」生成：单一墨黑圆润墨滴，内部粗圆角 Y 形透明留白，无字、无阴影、无外框。

### 固定登录图

```text
Use case: photorealistic-natural. Asset type: finished standalone full-bleed photographic landscape image for a portrait login hero, approximately 1024x1536 pixels (2:3 portrait). Reference image is composition and color guidance ONLY: reproduce the scenery in its LEFT 55 percent, without any of the interface. Create an independent photographic original, not a screenshot crop. Scene: magnificent jagged alpine snow-covered mountain range above a clear teal turquoise lake, rich deep blue-green water, forested shore, wisps of soft mist above remote evergreen trees and the lake. Warm golden sunset lights the upper snowy peaks and a few blush clouds against a muted blue sky. A charming red-orange vintage passenger train curves toward the viewer along railway tracks hugging the rocky right lakeshore, entirely visible in the lower right third. Composition: tallest mountain peak in upper third, lake occupying left and central parts, train at lower right third, generous naturally darker deep teal water at bottom left for later overlay text. Complete continuous scenery from sky through foreground, no bottom fade, no artificial overlay, no vignette. Sophisticated cinematic travel photography with realistic textures, restrained dramatic golden light, mature teal and warm gold palette, crisp mountains and train, convincing atmospheric depth. No text whatsoever, no typography, no logos, no watermarks, no UI, no buttons, no borders, no panels, no graphic elements. The entire canvas is only the photographic scene.
```

### 默认头像

```text
Create a single original default user avatar for YIMO, square composition. A calm gender-neutral abstract person bust, rounded head and shoulders, soft matte charcoal silhouette against a pale lake-gray-green background. Clean contemporary minimal profile illustration, balanced centered composition suitable for a circular crop, readable at 32 pixels. Flat restrained shapes with subtle natural depth, no facial detail, no text, no lettering, no logo, no border, no frame, no multiple avatars, no UI. Entire image is the avatar artwork.
```
