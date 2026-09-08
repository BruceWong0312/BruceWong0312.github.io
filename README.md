# 🏠 黄允 · 个人学术主页

> 🌐 **https://brucewong0312.github.io** ｜ English: [/en/](https://brucewong0312.github.io/en/)

南京大学政府管理学院博士研究生，研究方向为政策扩散、产业政策、人工智能与应急管理。

## 📂 目录

| 路径 | 说明 |
|---|---|
| `content/*.yml` | 📝 页面内容（姓名、简介、论文、项目、会议、能力），英文字段以 `_en` 结尾 |
| `build.py` | ⚙️ 生成网页：`python build.py` |
| `templates/` | 🧩 页面模板 |
| `assets/` | 🎨 样式与图片 |
| `docs/` | 📦 构建产物，GitHub Pages 发布目录（请勿手改） |

## 🚀 更新流程

```bash
python build.py                      # 1. 改完 content/*.yml 后重新生成
python -m http.server -d docs 8000   # 2. 本地预览 http://localhost:8000
git add -A && git commit -m "content: ..." && git push   # 3. 发布
```

## 📬 联系

📧 1906870153@qq.com
