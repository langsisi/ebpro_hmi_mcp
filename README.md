# ebpro-hmi-mcp

威纶通 EasyBuilder Pro 工程（`.cmtp` / `.emtp`）编辑 MCP 服务。

按 **控件描述 / 标签地址** 定位控件，直接改写工程文件里的字段（标签地址、范围上下限、描述、设备名），
不重建工程结构，改完自动回读校验。纯 Python 实现，**零第三方依赖**（AES 走 Windows 系统 API）。

---

## 支持的功能

### MCP 工具（6 个）

| 工具 | 功能 | 状态 |
|---|---|---|
| `hmi_open` | 打开工程，返回容器格式、EBPro 版本、archive 版本、是否加密、文件大小 | 可用 |
| `hmi_find_widgets` | 按描述（支持部分文字）或标签/地址查找控件；返回控件类型、6 个地址槽（设备名/地址/标签/tag_type/数据宽度）、范围上下限、可改字段清单 | 可用 |
| `hmi_set_widgets` | 批量改字段：`tag`（标签地址）、`limits`（4 个范围上下限）、`new_description`、`device`，或 `fields` 指定任意字段 | 可用 |
| `hmi_apply_csv` | 按 CSV 批量改（列：描述,标签,设备下限,设备上限,输入下限,输入上限,新描述） | 可用 |
| `hmi_save` | 另存为新工程文件；写盘前用新流重新定位被改控件并逐字段比对，不一致就中止；拒绝覆盖原文件 | 可用 |
| `hmi_verify` | 只读自检：解析 → 重新打包 → 与原始文件逐字节比对 | 可用 |

### 已实测验证（20 MB 真实工程 cMT2109X2）

- 容器解包 / 打包**字节完全一致**（AES-128-ECB，key 与填充规则已复现）
- 按描述定位控件：约 0.05 秒
- 改地址 `VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,0]` → `[2,1]`，等长替换，EBPro 打开正常
- 改范围上下限 `(-50,50,0,9999)` → `(-100,100,0,200)`，回读一致
- 保存后重新解析，控件数量与各字段值全部一致

### 能改的字段

| 字段名 | 含义 | 适用控件 |
|---|---|---|
| `description` | 控件描述文字 | 全部 |
| `slot0.address` ~ `slot5.address` | 各地址槽的地址（`VAR://...` 直连标签写法） | 全部（按控件类型用到的槽） |
| `slot0.tag` ~ `slot5.tag` | 各地址槽的用户标签（tag_type=2 时生效） | 全部 |
| `slotN.device_name` | 该槽绑定的 PLC 设备名 | 全部 |
| `limits` | 范围上下限 `[设备下限, 设备上限, 输入下限, 输入上限]` | 数值输入 0x1D / 数值显示 0x1E |
| `int_digits` | 小数点以上位数 | 数值输入 0x1D / 数值显示 0x1E |
| `frac_digits` | 小数点以下位数 | 数值输入 0x1D / 数值显示 0x1E |
| `device_frac_digits` | 设备端小数位数 | 数值输入 0x1D / 数值显示 0x1E |
| `data_format` | 资料格式（7 = 16-bit Signed） | 数值输入 0x1D / 数值显示 0x1E |
| `slotN.data_width` | 数据宽度 | 全部 |

控件类型覆盖情况：

- **完整支持**（含类型专有字段）：数值输入 `0x1D`、数值显示 `0x1E`
- **公共字段可改**（描述/设备/地址/标签）：文字、位图、指示灯、切换开关、ASCII、功能键、柱状图、趋势图、报警、选项列表等 `0x15`–`0x43`
- **只读跳过**：EBPro 的 wtk 复合控件（`0x44`–`0x75`），无长度前缀，整块原样保留

---

## 已知限制

1. **没有"按页号"定位**。EBPro 的 wtk 复合控件没有长度前缀、内部还会注册未知对象类，导致 MFC 类索引表漂移——任何"顺序遍历窗口表"的解析都会在中途错位（参考实现 emtp_toolkit v1.0.4 也挂在同一个偏移）。本工具因此改用**锚点定位**：按描述 / 标签字符串字节级搜索，不依赖窗口边界，所以稳，但暂时拿不到页号。
2. **只支持 Windows**：AES 通过 `ctypes` 调用系统 `bcrypt.dll`，没有 pycryptodome 时不跨平台。
3. **只覆盖到控件公共头 + 数值控件字段**；其他控件类型的高级参数（样式、动画、多语言等）尚未解析，需要时按 `objects.py` 里的类型分支扩展。
4. 修改后建议在 EBPro 里打开编译确认；工具只保证字节结构与字段值自洽，不替代 EBPro 的语义校验。

---

## 安装与运行

要求：Windows + Python 3.10+（实测 3.12）。不需要 `pip install` 任何东西。

```powershell
# 直接跑 MCP（stdio）
E:\Code\MCP\_tools\Python312\python.exe e:\Code\MCP\ebpro-hmi-mcp\mcp_server.py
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
  container.py   容器头解析 + AES-128-ECB 解包/打包（Windows BCrypt）
  carchive.py    MFC CArchive 流读写（CStringW / std::wstring / 对象索引表）
  objects.py     控件字段布局解析（按类型码读取公共头与类型专有字段）
  fields.py      字段跨度替换（长度可变也不破坏其它字节）
  anchor.py      锚点定位（按描述字节搜索 + 前向确定性解析）
  document.py    会话、批量改、保存闸门（改完回读逐字段比对）
  sections.py    窗口表遍历（诊断用；遇到 wtk 复合控件会中止）
mcp_server.py    stdio JSON-RPC MCP 服务（6 个工具）
tools/
  probe_pages.py  按描述查控件 / 改字段 / 另存（命令行）
  set_field.py    按描述改任意单个字段
  batch_digits.py 批量改小数点位数（按描述子串 + 腔号过滤）
  digits_report.py 统计控件当前格式（位数/上下限分组）
  probe_container.py  容器解包/打包一致性自检
  test_mcp.py     MCP 冒烟测试（走 stdio 全链路）
  dump_head.py / dump_obj.py / trace_*.py  窗口与控件解析轨迹诊断
```

---

## 命令行用法

```powershell
# 查控件
python tools/probe_pages.py 工程.cmtp --描述 "A腔3层1区腔内控制温度补偿输入"

# 改上下限并另存
python tools/probe_pages.py 工程.cmtp --描述 "..." --上下限 "-100,100,0,200" --输出 out\new.cmtp

# 改单个字段（如地址）
python tools/set_field.py 工程.cmtp "A腔3层1区腔内控制温度补偿输入" slot0.address "VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,1]" out\new.cmtp

# 容器自检
python tools/probe_container.py 工程.cmtp
```

### CSV 批量格式

```csv
描述,标签,设备下限,设备上限,输入下限,输入上限,新描述
A腔3层1区腔内控制温度补偿输入,VAR://AOvenRetain.iOvenTempOffset_Ctrl[2,1],-100,100,0,200,
B腔1层2区腔内控制温度补偿输入,,0,150,0,150,补偿输入(改)
```

缺列可省；只填了的列才会被改。

---

## 安全闸门

1. **未修改时**：解析后重新打包必须与原始文件**逐字节一致**，否则拒绝写文件。
2. **有修改时**：只替换登记过的字段字节跨度，其余字节原样保留（不重建结构）。
3. **写盘前**：用新流重新定位每个被改控件，逐字段比对必须等于期望值，否则中止。
4. **不允许覆盖原工程文件**，只做另存。

---

## 实现要点

- **容器**：`<u32 format><FFFEFF><u8 len><UTF-16 版本><u32 format2><u32 blob_len><AES-128-ECB 密文>`；明文尾部追加 `0x54` 再补 `0x00` 到 16 字节对齐。
- **字符串**：`CStringW` = `FF FE FF` + `u8 字符数` + UTF-16LE；`std::wstring` = `u16 UTF-8 字节数` + UTF-8。
- **对象**：MFC `m_pLoadArray` 索引表，`0xFFFF` 表示新类（后跟 schema + 类名），`0x8000|idx` 表示类引用。
- **锚点**：控件描述总是紧跟类型字节，且是 `CStringW`；定位后按版本号确定字段顺序前向解析，无需知道控件边界。
- **改写**：每个可编辑字段记录 `[start, end)` 跨度与编码方式，保存时从后往前替换。

---

## 后续扩展方向

- 窗口标题 → 控件清单映射（补页号显示）
- 更多控件类型的专有字段（滑动开关、字状态设定、多状态开关等）
- 工程级操作：标签库查询、批量重编号、地址批量偏移
- 修改前后对比报告（导出 CSV 差异）

## 说明

`vendor/`（若有）内是第三方闭源 wheel 的解包源码，仅作格式对照参考，**运行时不引用**，也不随本仓库分发。
