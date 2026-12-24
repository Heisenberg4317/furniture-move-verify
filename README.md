# Furniture Move Verify

用 Codex 对照原图、家具移动指令和生成图，逐件核验位置、朝向、外观与数量。输出包括估计顶视图、中文判断依据、加权评分和全部移动是否完成的严格结论。也可用于排查指令冲突和筛选 DPO 偏好对。

![合成客厅示意图，展示沙发朝向、保留家具和门口通道](assets/example-layout.svg)

图中使用合成布局演示标注方式。真实照片的单视角估计无法替代现场测量。

## 在 Codex 中使用

1. 在 GitHub 点击 **Code → Download ZIP**，解压后把含有 `SKILL.md` 的文件夹改名为 `furniture-move-verify`。
2. 将整个文件夹放到用户目录下的 `.agents/skills/` 中。Windows 下的最终路径应为 `%USERPROFILE%\.agents\skills\furniture-move-verify\SKILL.md`。macOS 和 Linux 下为 `~/.agents/skills/furniture-move-verify/SKILL.md`。只在某个项目中使用时，也可以安装到该项目的 `.agents/skills/`。
3. 在该文件夹中运行 `python -m pip install -r requirements.txt`，确保 Codex 执行脚本时使用同一 Python 环境。已在 Python 3.10 和 NumPy 2.2.6 上测试。墙面法向和相机校正脚本需要 NumPy。
4. 在 Codex 中打开含待评图片的项目，输入 `$furniture-move-verify` 选择技能。如果列表中尚未出现，重启 Codex 再试。

### 单图示例

在项目中准备 `source.jpg`、`prompt.txt` 和 `candidate.jpg`，然后将下面的指令发给支持看图的 Codex。

```text
使用 $furniture-move-verify，对照 source.jpg、prompt.txt 和 candidate.jpg。
检查移动要求能否实现，绘制原图和生成图的估计顶视图，标出朝向、置信度及通行要求。
逐件说明得分和扣分依据，输出加权与严格结论。将 JSON 和顶视图保存到 outputs/。
```

### 偏好对示例

```text
使用 $furniture-move-verify 对照 source.jpg 和 prompt.txt，
分别审核 chosen.jpg 与 rejected.jpg。核对 chosen 是否完成全部指定移动，
检查 rejected 是否只漏移一件。保留原标签，列出需要人工核对的证据。
```

## 如何看分数

| 项目 | 默认规则 |
| --- | --- |
| 目标与保留 | 指定对象占 70%，其余保留项占 30%。若没有保留项，指定对象占 100% |
| 单件目标 | 位置占 55%，朝向占 25%，身份与结构占 20%。不适用的维度由其余维度按比例分摊 |
| 数量和结构 | 身份、数量或结构核验失败，该目标计 0 分 |
| 加权通过 | 指令可行，指定对象的适用指标可判定，必要检查通过，且总分下界至少为 60 分 |
| 严格通过 | 所有指定对象的适用指标与必要检查全部通过。筛选 DPO 的 chosen 使用此标准 |
| 证据不足 | 分数保留上下界。指令冲突、关键物件遮挡或通行条件不明时，需结合逐项结论查看原因 |

例如，沙发搬到了前景，但仍挡住指令明确要求保留的门口通道，即使加权分超过 60 分，必要检查也会阻止通过。

## 本地运行示例

在仓库根目录执行以下命令即可测试评分、绘图和单元测试。Windows 使用 PowerShell，macOS 或 Linux 可按本机环境将 `python` 换成 `python3`。

```shell
python -m pip install -r requirements.txt
python scripts/score_verification.py assets/example-observations.json --output outputs/score.json
python scripts/render_topview.py assets/example-layout.json --output outputs/layout.svg
python -m unittest discover -s scripts -p "test_*.py"
```

第一个示例使用预先写好的合成观察记录，预期结果为 100 分、两项移动全部完成。第二个示例从合成坐标生成 SVG。实际审核时，Codex 需要直接查看原始图像并记录证据，脚本负责校验输入、计算分数和绘制布局。仓库没有包含视觉模型权重、训练集或真实客户照片。

## 参考文档

- [技能入口](SKILL.md)
- [评分与判定规则](references/judgment.md) 和 [逐图评分 JSON 格式](references/verification-format.md)
- [顶视图格式](references/topview-format.md) 和 [空间几何检查](references/geometry.md)
- [墙面法向与相机校正](references/wall-normals.md)
- [批量运行与结果复用](references/batch.md)
- [人工复核与修订](references/human-review-revisions.md)
