# ebpro-hmi-mcp

威纶通 EasyBuilder Pro 工程（`.cmtp` / `.emtp`）编辑 MCP 服务。

按**控件描述 / 标签地址 / 窗口名称（页面）**定位控件，直接改写工程文件里的字段（标签地址、范围上下限、描述、设备名、小数点位数、显示占位符、控件宽度），不重建工程结构，改完自动回读校验。纯 Python 实现，**零第三方依赖**（AES 走 Windows 系统 API）。

**关键词**：威纶通、威纶、Weintek、EasyBuilder Pro、EBPro、EasyBuilder 8000、HMI、触摸屏、人机界面、组态工程、工程文件解析、`.cmtp`、`.emtp`、CArchive、MFC 序列化、AES-128-ECB 工程解密、控件批量修改、数值控件、数值输入、数值显示、小数点位数、显示格式、显示占位符、控件宽度、标签地址、PLC 地址、范围上下限、MCP、Model Context Protocol、Trae、AI 助手调用。

---

## 功能概述

### MCP 工具（6 个）

| 工具 | 功能 | 说明 |
|------|------|------|
| `hmi_open` | 打开工程，返回容器格式、EBPro 版本、archive 版本、是否加密、文件大小 | 初始化会话 |
| `hmi_find_widgets` | 按描述或标签/地址查找控件，返回控件类型、6 个地址槽、范围上下限、可改字段清单 | 查询定位 |
| `hmi_set_widgets` | 批量修改字段：`tag`、`limits`、`new_description`、`device` 或 `fields` 指定任意字段（含 `op_log_enabled`、`op_log_source`、`security_str2`） | 批量编辑 |
| `hmi_apply_csv` | 按 CSV 批量修改（列：描述,标签,设备下限,设备上限,输入下限,输入上限,新描述） | CSV 导入 |
| `hmi_save` | 另存为新工程文件；写盘前用新流重新定位被改控件并逐字段比对 | 安全保存 |
| `hmi_verify` | 只读自检：解析 → 重新打包 → 与原始文件逐字节比对 | 数据校验 |

### 已验证功能

- ✅ 容器解包/打包**字节完全一致**（AES-128-ECB）
- ✅ 按描述定位控件（约 0.05 秒）
- ✅ 修改标签地址（如 `VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,0]` → `[2,1]`）
- ✅ 修改范围上下限（`-50,50,0,9999` → `-100,100,0,200`）
- ✅ 按窗口名称整页批量修改格式（小数位数 + 显示占位符同步）
- ✅ 位数加宽后自动调整控件宽度（保持中心对称）
- ✅ 批量设置控件描述（`description`），供画面与操作记录引用
- ✅ 批量启用/禁用**操作记录**，描述来源可设为「元件描述」或「自定义文字」
- ✅ 批量修改**资料取样**（存盘）通道的小数点位数

---

## 可编辑字段

| 字段名 | 含义 | 适用控件类型 |
|--------|------|--------------|
| `description` | 控件描述文字 | 全部 |
| `slot0.address` ~ `slot5.address` | 各地址槽的地址 | 全部 |
| `slot0.tag` ~ `slot5.tag` | 各地址槽的用户标签 | 全部 |
| `slotN.device_name` | PLC 设备名 | 全部 |
| `limits` | 范围上下限 `[设备下限, 设备上限, 输入下限, 输入上限]` | 数值输入/显示 |
| `int_digits` | 小数点以上位数 | 数值输入/显示 |
| `frac_digits` | 小数点以下位数 | 数值输入/显示 |
| `placeholder0` | 画面显示占位符（如 `###.#`） | 数值输入/显示 |
| `device_frac_digits` | 设备端小数位数 | 数值输入/显示 |
| `data_format` | 资料格式 | 数值输入/显示 |
| `rect.left/top/right/bottom` | 控件矩形区域 | 全部 |
| `op_log_enabled` | 是否启用操作记录：`1` 启用 / `0` 禁用 | 开关、按钮等通用控件 |
| `op_log_source` | 操作记录描述来源：`4` 元件描述 / `6` 自定义 | 同上 |
| `security_str2` | 操作记录「自定义」来源时显示的文字（UTF-8） | 同上 |
| `security_str1` | 操作记录标签名（EBPro 自动生成，一般不改动） | 同上 |

### 支持的控件类型

- **完整支持**：数值输入 `0x1D`、数值显示 `0x1E`
- **公共字段可改**：文字、位图、指示灯、切换开关、ASCII、功能键、柱状图、趋势图、报警、选项列表等
- **只读跳过**：wtk 复合控件（`0x44`–`0x75`）

---

## 已知限制

1. **不支持"按页号"定位**：工程文件里不存页号，请用「窗口名称」定位
2. **仅支持 Windows**：AES 通过 `ctypes` 调用系统 `bcrypt.dll`
3. **覆盖范围**：仅支持控件公共头 + 数值控件字段，其他控件类型待扩展

---

## 安装与运行

**环境要求**：Windows + Python 3.10+

### 直接运行 MCP 服务

```powershell
python.exe mcp_server.py
```

### 注册到 TRAE / Claude Desktop

```json
{
  "mcpServers": {
    "ebpro-hmi": {
      "command": "python.exe 的绝对路径",
      "args": ["<仓库目录>/mcp_server.py"],
      "env": { "PYTHONIOENCODING": "utf-8" }
    }
  }
}
```

---

## 目录结构

```
ebpro_hmi/
  container.py    - 容器头解析 + AES-128-ECB 解包/打包
  carchive.py     - MFC CArchive 流读写
  objects.py      - 控件字段布局解析
  fields.py       - 字段跨度替换
  anchor.py       - 锚点定位（按描述/窗口名称）
  document.py     - 会话管理、批量修改、保存闸门
  sections.py     - 窗口表遍历（诊断用）
mcp_server.py     - stdio JSON-RPC MCP 服务
tools/
  probe_pages.py       - 按描述查控件
  set_field.py         - 按描述改单个字段
  batch_digits.py      - 批量改小数点位数
  list_windows.py      - 列出所有窗口及控件数量
  window_set.py        - 按窗口名称批量改字段
  set_oplog.py         - 按窗口批量设置操作记录（启用/来源/自定义文字）
  set_sampling.py      - 批量修改资料取样通道的小数点位数
  probe_container.py   - 容器自检
  test_mcp.py          - MCP 冒烟测试
  dump_head.py / dump_obj.py / trace_*.py - 诊断工具
```

---

## 命令行用法

### 查控件

```powershell
python tools/probe_pages.py 工程.cmtp --描述 "A腔3层1区腔内控制温度补偿输入"
```

### 修改上下限并另存

```powershell
python tools/probe_pages.py 工程.cmtp --描述 "..." --上下限 "-100,100,0,200" --输出 out\new.cmtp
```

### 按窗口名称整页批量改格式

```powershell
# 小数点以上 2 位 / 以下 2 位
python tools/window_set.py 工程.cmtp out\new.cmtp --窗口 "A腔温度修正_1" --字段 "int_digits=2,frac_digits=2" --类型 "1D,1E"

# 一次处理多个窗口
python tools/window_set.py 工程.cmtp out\new.cmtp --窗口 "A腔温度修正_2,B腔温度修正_1" --字段 "int_digits=3,frac_digits=2" --类型 "1E"
```

### 只改指定格式的控件

```powershell
# 只改当前是 (3,1) 的控件
python tools/window_set.py 工程.cmtp out\new.cmtp --窗口 "A腔参数设置" --字段 "int_digits=3,frac_digits=2" --类型 "1D,1E" --筛选 "3,1"
```

### 位数加宽后调整控件宽度

```powershell
# 保持中心不变，把宽度统一为 54
python tools/window_set.py 工程.cmtp out\new.cmtp --窗口 "A腔温度修正_1" --类型 "1E" --宽度 54
```

### 设置控件描述

```powershell
# 单个控件：按描述定位后改描述
python tools/set_field.py 工程.cmtp out\new.cmtp --描述 "旧描述" --新描述 "新描述"

# 整页控件统一改描述（会覆盖该页所有匹配类型的控件）
python tools/window_set.py 工程.cmtp out\new.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --字段 "description=手动操作开关"
```

### 设置操作记录

操作记录（Operation Log）是控件属性里的选项：启用后，操作会记入历史记录；显示文字可选「元件描述」或「自定义」。
对应字段：`op_log_enabled`（1/0）、`op_log_source`（4=元件描述，6=自定义）、`security_str2`（自定义文字）。

```powershell
# 整页所有开关：启用操作记录，来源改为元件描述，并清空自定义文字
python tools/set_oplog.py 工程.cmtp out\new.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --启用 1 --来源 元件描述 --清空文本 1

# 只处理地址含关键字的控件（如只处理关门按钮），禁用操作记录
python tools/set_oplog.py 工程.cmtp out\new.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --地址 "CylManClose" --启用 0

# 来源改为自定义，并指定显示文字
python tools/set_oplog.py 工程.cmtp out\new.cmtp --窗口 "手动操作-腔体门" --类型 "1B" --来源 自定义 --文本 "A腔门开"
```

> 不填的参数表示不改动。PowerShell 下清空文字请用 `--清空文本 1`（直接传空字符串会丢失参数）。
> 想让操作记录显示“元件描述”，需先给控件设置 `description`，否则记录里该字段为空。

### 修改资料取样（存盘）小数位数

资料取样不是画面控件，每个存盘条目下有一张通道表（每个通道 11 字节：资料格式、整数位数、**小数位数**等）。
工具按 `01 00 03 00 00 00` + 11 字节等距重复识别通道表，只改小数位那 2 字节。

```powershell
# 先只读查看有几张表、各条数、当前小数位分布
python tools/set_sampling.py 工程.cmtp --只读

# 全部表的通道小数位统一改为 2 位
python tools/set_sampling.py 工程.cmtp out\new.cmtp --位数 2

# 只改第 1 张表（A腔温度存盘）
python tools/set_sampling.py 工程.cmtp out\new.cmtp --位数 2 --表 "1"
```

### 列出所有窗口

```powershell
python tools/list_windows.py 工程.cmtp
python tools/list_windows.py 工程.cmtp "温度修正"  # 标题含关键字的窗口
```

### CSV 批量格式

```csv
描述,标签,设备下限,设备上限,输入下限,输入上限,新描述
A腔3层1区腔内控制温度补偿输入,VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,1],-100,100,0,200,
B腔1层2区腔内控制温度补偿输入,,0,150,0,150,补偿输入(改)
```

---

## 安全机制

1. **未修改时**：解析后重新打包必须与原始文件逐字节一致，否则拒绝写文件
2. **有修改时**：只替换登记过的字段字节跨度，其余字节原样保留
3. **写盘前**：用新流重新定位每个被改控件，逐字段比对必须等于期望值
4. **禁止覆盖**：只允许另存为新文件

---

## 实现技术

- **容器格式**：`<u32 format><FFFEFF><u8 len><UTF-16 版本><u32 format2><u32 blob_len><AES-128-ECB 密文>`
- **字符串格式**：`CStringW` = `FF FE FF` + `u8 字符数` + UTF-16LE
- **对象序列化**：MFC `m_pLoadArray` 索引表
- **变长替换**：从后往前替换，自动处理位移

---

## 后续扩展

- 窗口名称与页号对照表导出
- 更多控件类型支持（滑动开关、字状态设定等）
- 工程级操作（标签库查询、批量重编号）
- 修改前后对比报告

---

## 运行依赖

- Windows 操作系统
- Python 3.10+
- **无需安装任何第三方包**（AES 使用 Windows 系统 API）