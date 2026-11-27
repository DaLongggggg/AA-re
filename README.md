# AA-re

《Axis & Allies》（2004，TimeGate Studios / Atari）的逆向与粉丝 wiki 项目。
A reverse-engineering and fan-wiki project for *Axis & Allies* (2004).

> 状态：建设中 / Work in progress

## 内容

| 目录 | 说明 |
|---|---|
| [`campaign-museum/`](campaign-museum/index.html) | **战役博物馆**：盟军与轴心两大战役的任务、地图、简报与过场影片 |
| [`unit-codex/`](unit-codex/index.html) | **单位图鉴**：五大国的单位、建筑与将军的属性、技能与外观 |

两个站点都是纯静态页面（HTML + CSS + 原生 JS + JSON），不依赖任何外部 CDN，可以离线打开，也可以直接部署到任意静态托管（如 GitHub Pages）。

## 本地预览

直接双击 `index.html`，或在本目录启动一个静态服务器：

```bash
python -m http.server 8000
# 然后访问 http://localhost:8000/
```

## 数据来源

页面里的名称、数值、地图与素材都来自游戏安装目录中的资源文件，经「解包 → 解析 → 转码」管线自动生成，不靠手工录入。
原始资源包（`.rwd`）及其全量解包数据**不在本仓库内**。

## 版权与致谢

- 本项目是非商业、非官方的粉丝作品，与 Atari、TimeGate Studios、Hasbro 无关。
- 游戏及其美术、音频、文本素材的版权归各自权利人所有；*Axis & Allies* 是 Hasbro / Wizards of the Coast 的商标。
- 简体中文文本来自社区汉化补丁，版权归其作者。
