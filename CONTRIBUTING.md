# Contributing

感谢你愿意一起维护这个项目。

## 开发流程

1. 新建分支。
2. 完成一项小改动。
3. 跑测试和基础验证。
4. 提交 commit。
5. 发起 Pull Request。

## 推荐规范

- 保持改动尽量小。
- 每个 commit 只做一类事情。
- 新增功能时尽量补测试。
- 修改解析逻辑时同时更新报告或文档。

## 提交信息建议

```text
feat: add ingestion report
fix: strict exact lookup fallback
docs: improve README
test: add parser coverage
refactor: split ingestion pipeline
```

## 本地检查

提交前建议至少运行：

```powershell
pytest
python scripts\07_ingestion_report.py
```

如果改了检索逻辑，再跑：

```powershell
python scripts\06_run_eval.py
```

## Pull Request

PR 里建议写清楚：

- 改了什么
- 为什么改
- 怎么验证
- 有没有副作用

