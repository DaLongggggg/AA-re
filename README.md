# AA-re

《Axis & Allies》（2004，TimeGate Studios / Atari）的逆向与粉丝 wiki 项目。
A reverse-engineering and fan-wiki project for *Axis & Allies* (2004).

[打开网页试玩与资料馆](https://dalongggggg.github.io/AA-re/)

## 内容

| 目录 | 说明 |
|---|---|
| [`skirmish/`](skirmish/index.html) | **圣洛遭遇战**。在原版圣洛地形上招募、指挥美军步兵团，与电脑对手争夺据点。 |
| [`campaign-museum/`](campaign-museum/index.html) | **战役博物馆**：盟军与轴心两大战役的任务、地图、简报与过场影片 |
| [`unit-codex/`](unit-codex/index.html) | **单位图鉴**：五大国的单位、建筑与将军的属性、技能与外观 |

试玩和两个资料站都可离线打开，也可部署到 GitHub Pages 等静态托管服务。

## 本地预览

直接双击 `index.html`，或在本目录启动一个静态服务器：

```bash
python -m http.server 8000
# 然后访问 http://localhost:8000/
```

## 数据来源

两个资料站的名称、数值、地图与素材由游戏资源解包、解析和转码生成。网页试玩复用原版圣洛地形及步兵团编制、招募价。移动、交战、敌军和占领规则为本作试玩设计。
原始资源包（`.rwd`）及其全量解包数据**不在本仓库内**。

## 版权与致谢

- 本项目是非商业、非官方的粉丝作品，与 Atari、TimeGate Studios、Hasbro 无关。
- 游戏及其美术、音频、文本素材的版权归各自权利人所有；*Axis & Allies* 是 Hasbro / Wizards of the Coast 的商标。
- 简体中文文本来自社区汉化补丁，版权归其作者。
