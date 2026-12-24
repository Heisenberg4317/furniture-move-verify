# 批处理已记录的证据

从现有索引按路径生成 jobs.json。每个原图只做一次 plan，每个候选单列 plan 和 score。倾斜案例按需加 tilt。各路径相对清单。示例为单个候选的两个步骤。

```json
[
 {"id":"C33_src","op":"plan","data":"source.json","bind":["source.jpg","camera.json"]},
 {"id":"C33_1","op":"score","data":"observations.json","bind":["source.jpg","candidate.jpg","prompt.txt","source.json","candidate.json"]}
]
```

运行 `python -B <skill-dir>/scripts/batch_review.py jobs.json --out work --check`。只读 pending.json 中的变化项。same 表示已绑定文件、规则、脚本与产物摘要相符。new、inspect、error 要定位原因，涉及照片、prompt、标注或人工意见变化的先更新视觉判断。把实际依赖都列入 bind，包括外部修订和相机文件，原图计划将对应图片放首位。未完整绑定的记录不能证明可复用。用户指定重查时直接重看。

检查后去掉 --check 运行，前后两次使用同一组选项。--force 仅强制重算。summary.json 的 directory 指向每项 result.json 和顶视图 plan.svg。未提供 bind 时逐次计算。按当前默认规则重评旧证据加 --current，原配置记录在汇总文件。原样回放或用户自定规则时沿用输入 config。墙名拥挤可加 --legend 将重复标签移至图例。

评分输入可将 requested_objects 的 metrics、unrequested_objects 的 preservation、required_checks 的 result 简写为 [status,score,confidence,reason_zh,evidence]，第六项可存额外字段。允许数组和原对象混用。批处理会展开并用原评分器校验。完整格式仍可直接用 score_verification.py。
