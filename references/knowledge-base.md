# 知识库接入

11类目标（knowledge_base_kb_adapters.TARGET_TYPES），本地5类零凭证，联网6类需凭证。
状态文件 `~/.index-advisor/kb_state.json`（INDEX_ADVISOR_KB_STATE 覆盖）。

## 本地类型（离线可用）

| 类型 | 参数 | 行为 |
|---|---|---|
| markdown | path=目录 | 写 指数卡/晨报/对比/方案/政策 子目录 + 指数投资MOC.md |
| obsidian | path=vault | 同markdown（frontmatter带aliases/tags，MOC带wiki双链） |
| json | path=目录 | 整bundle落 index_bundle.json（任意系统二次导入） |
| csv | path=目录 | signals.csv / compare.csv / plan.csv（utf-8-sig，Excel直开） |
| sqlite | path=db文件 | 分析运行记录入库（knowledge_base_store，父目录自动创建） |

## 联网类型

| 类型 | 凭证（环境变量） | options |
|---|---|---|
| ima | IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY（或 ~/.config/ima/） | notebook_id（笔记夹）、kb_id（挂知识库） |
| dify | DIFY_API_KEY（数据集API Key）；DIFY_BASE_URL 可覆盖私有化端点 | dataset_id 或 dataset=数据集名 |
| notion | NOTION_TOKEN | database_id（集成需授权该库） |
| yuque | YUQUE_TOKEN | repo=用户名/知识库 |
| siyuan | SIYUAN_TOKEN（可选） | notebook=笔记本ID；endpoint可覆盖 |
| flomo | FLOMO_WEBHOOK | webhook=https://flomoapp.com/iwh/xxx |

统一行为：md5幂等三态（unchanged/updated/created；ima无覆盖接口→变更追加"更新"段）；
单目标失败不拖垮其它目标（run_sync失败隔离）。

## 笔记类型（knowledge_base_kb_render）

- **指数卡**：估值分位+档位+定投信号+纵向画像（frontmatter: code/tier/category，aliases=指数名）；
- **晨报**：全池信号表（档位/建议/倍数）+ERP；
- **对比笔记**：横向对比矩阵表；
- **方案笔记**：配置表+纪律规则；
- **政策笔记**：命中主题强度+映射指数；
- **MOC**：索引页（双链到全部指数卡与历史晨报）。

## CLI

```bash
python kb_cli.py add-target <名称> --type markdown --path <目录> [--option k=v]*
python kb_cli.py sync-index 000300,399006 [--target 名称]
python kb_cli.py sync-digest 000300,000905,399006
python kb_cli.py sync-compare 000300,399006
python kb_cli.py sync-plan --risk balanced --capital 100000
python kb_cli.py sync-policy "政策文本..."
python kb_cli.py search 低估 [--target 名称]
python kb_cli.py read <名称>
python kb_cli.py list-targets / remove-target <名称>
```

MCP等价工具：add_kb_target / list_kb_targets / sync_to_knowledge_base / search_knowledge。

## 读取端

`knowledge_base_kb_reader.search_markdown(keyword, target)`：本地目标全文检索，
返回frontmatter+snippet；`dify_retrieve(query)` 走Dify retrieve API召回。
