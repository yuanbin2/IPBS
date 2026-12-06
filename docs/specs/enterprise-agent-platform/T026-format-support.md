# T026：各格式支持范围与质量门槛（B-121，FR-003）

> 解析器实现：`apps/agent_api/services/rag/parsers.py`；验证：`manage.py verify_t026`（七场景全过）。

## 冻结的资源/质量限制

| 限制 | 值 |
| --- | --- |
| 单文件大小 | ≤ 20 MB（超出 → `PayloadTooLargeError` 明确拒绝） |
| PDF 页数 | ≤ 200 页 |
| 扫描件判定 | 每页平均可见字符 < 100 → `quality_state=needs_review`（须人工校对，绝不标记可靠就绪） |

## 各格式支持范围

| 格式 | 支持 | 定位 | 质量门槛 | 说明 |
| --- | --- | --- | --- | --- |
| text/markdown、text/plain | ✅ | 段落序号 | ready | 直通 + 段落切分 |
| text/html | ✅ | — | ready | 清洗 script/style/noscript/nav/header/footer |
| application/pdf | ✅ | **页码** | ready / **needs_review** | pypdf；扫描件（无文本层）自动降级人工校对 |
| DOCX | ⚠️ 可选 | 段落序号 | ready | 需安装 python-docx；未安装时明确报「解析器未启用」 |
| 图片/音频/其他 | ❌ | — | — | `UnsupportedContentTypeError` 明确拒绝（绝不静默当纯文本） |

## 损坏/异常输入的反馈契约

| 输入 | 行为 |
| --- | --- |
| 损坏 PDF 字节流 | 可解释异常（pypdf 错误族 Pdf* 前缀），不 crash、不标可靠 |
| 超 20 MB | `PayloadTooLargeError`（含实际大小与限额） |
| 不支持类型 | `UnsupportedContentTypeError`（含支持列表） |
| 空文本/无文本层 PDF | `needs_review` + 警告「scanned-or-low-quality」 |

## 验证证据（verify_t026 七场景）

S1 文本往返/段落定位 ✅；S2 HTML 清洗对照 ✅；S3 PDF 文本往返+页码定位 ✅；S4 扫描件降级 ✅；S5 损坏可解释 ✅；S6 超限反馈 ✅；S7 未支持拒绝 ✅。
