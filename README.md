# 游戏王制卡器 JSON 生成 & 日文注音工具（furigana-tool）

专为游戏王 DIY 卡包打造的一步到位工具（**纯 Python 标准库实现，零外部依赖**）：直接读取 `MDPro3 DIY Studio` 卡包数据，自动将中文 K 语言效果译为日文 OCG 文本、加上标准 `[漢(かん)]` / `[L(リンク)]` / `[罠(トラップ)]` 振假名，并导出第三方 **YGOCardMaker** 可直接导入的单卡 JSON。

## 核心特性

- **一步到位生成第三方制卡器 JSON**（兼容 `D:\Cardmaker\YGOCardMaker.exe` 导入格式）：
  - 直接读取 `D:\Project\mdpro3-diy-studio\workspace\packs` 下的全部卡包（如 `GMN1` / `GPT1` / `DBAI`），也支持导入任意本地卡包 JSON。
  - **智能卡模策略**（默认对齐你的习惯）：
    - 连接怪兽 → 现代卡模（`template: 0`）
    - 灵摆怪兽 → 第 9 期卡模（`template_index: 5`）
    - 其余怪兽与魔法·陷阱 → 第 8 期卡模（`template_index: 4`）
    - 支持整包策略切换与单卡独立覆盖。
  - 卡图 `image` 默认内置 16×16 极小空白占位 PNG（防止制卡器解析空字符串闪退，导入后直接替换为正式插画即可）；卡名默认保留中文（网页中可随时修改），自动生成卡密、卡包编号（如 `GMN1-JP001`）、种族/属性/星阶/连接箭头及金属描边卡名配色。
  - 支持**单卡下载**、**一键整包写入本地目录**与**下载整包 ZIP**。
- **离线游戏王中译日 K 语言引擎**：按游戏王 OCG 日文语法（SVO → SOV、量词后置、缩写与条件/处理句式）将中文效果翻成地道日文，并提供 `data/cn2jp_dict.json` 自定义字段译名映射（默认含 `吉米奈 → ジェミナイ`、`极其 → キワメテ`）。
- **高精度游戏王日文振假名引擎**：覆盖 14,202 张官方日文效果卡语料（直命中率 >99.85%），支持 `[L(リンク)]` / `[S(シンクロ)]` / `[X(エクシーズ)]` / `[P(ペンデュラム)]` / `[EX(エクストラ)]` / `[罠(トラップ)]` 及全部游戏王特殊读音与语境消歧；支持 `data/custom_dict.json` 自定义振假名词典与实体卡风格 `<ruby>` 实时预览。

## 快速使用

### 1. 网页界面（推荐）

双击 `启动注音工具.bat`，或命令行运行：

```powershell
py server.py
```

默认打开 `http://127.0.0.1:8765`，包含两个页签：
- **🎴 制卡器 JSON 生成**：读取工坊卡包 → 在线核对/微调日文与注音 → 预览效果框 → 批量导出单卡 JSON 或 ZIP。
- **振 日文注音**：独立对任意日文效果文本自动注音或去注音还原。

### 2. 命令行批量导出制卡器 JSON

```powershell
# 整包导出 GMN1 到 output\GMN1（按中文卡名命名）
py export_cardmaker.py GMN1

# 指定输出目录或仅导出特定卡密
py export_cardmaker.py GPT1 -o "C:\Users\Mrxrm\OneDrive\Dokument\杂物\卡牌\GPT1"
py export_cardmaker.py GMN1 --ids 99200001,99200007 -o output\sample
```

### 3. 命令行纯日文注音

```powershell
py furigana.py "Lモンスターを含むサイバース族モンスター2体以上"
py furigana.py -i input.txt -o output.txt --show-warnings
py furigana.py --strip "[L(リンク)]モンスターを[含(ふく)]む"
```

## 运行测试

```powershell
py -m unittest discover -v
```
