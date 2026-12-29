---
name: 05-scsp
description: 通过 Orca 新建 Claude Code 终端执行视频生成、查询与下载，主 Agent 接收结果。MINIMAX-H3 Light2V加速-多参极速创作台。用 U06 原始工作流 JSON（U06-minimax_h3_lightX2v多图参考生视频V5）经 Zealman 面板代理直连 ComfyUI 生成视频（最多 9 张参考图 + 3 段参考音频 + 六段式提示词），提交任务、轮询结果、下载到本集 视频/。默认走闹闹版 U00、0.4MP，只有用户明确要求更换时才换；用户也可以选面板上的其他工作流（闹闹版 U00、U22、U08、U30、U06V9、U0X 群主无限版）或视频后处理（插帧、去字幕），选定后再用选项选该工作流的设置。端点地址是动态参数（如 https://uu519552-xxx.seetacloud.com:8443），每次开机可能变，支持多台机器端点列表并发。只要用户提到 Zealman、API-U06、U06、U00、闹闹版、U22、U08、U30、U06V9、U0X、群主无限版、无限版、旋钮、dial、插帧、补帧、去字幕、换工作流、seetacloud 端点、"拿这个提示词去生成/跑一下/提交生成"、把 h3_提示词 某组送去生成、查某个 prompt_id 的结果，就用这个技能，即使没直接说出接口名。
argument-hint: "<endpoint> [h3_提示词/xx.md ...]"
arguments: [endpoint]
---

# MINIMAX-H3 视频生成（默认闹闹版 U00、0.4MP）

## 执行入口：Orca Claude Code 终端

用户调用本技能生成、查询或处理视频时，主 Agent 先通过 Orca 在**当前工作区**新建一个 Claude Code 终端，再将本次任务交给它执行。本节之后的工作流选择、素材核对、状态检查、预检、上传、提交、轮询与下载均由执行终端负责，主 Agent 负责传递已确认信息、处理必要问题并交付结果。

仅解释技能、查看规则或修改文档时不启动终端。已经执行或提交的任务不因调用本技能再次生成：已有 `prompt_id` 时只查询、恢复下载，不重提。

### 主 Agent：创建与交接

1. 读取环境中的 `orca-cli` 与 `orchestration` 技能，按其入口解析本会话 Orca 命令，加载当前版本指南和 `references/low-level-topology.md`。命令以当前指南为准，不固定私有环境路径。
2. 将本次任务写入临时 UTF-8 文件，包含：操作与用户授权范围、项目及本集绝对路径、本技能绝对路径、提示词文件及素材路径、端点、已确认参数、输出目录；已有任务须附 `prompt_id` 与账本位置。未提供的值明确标未定，不复制凭据到任务说明。
3. 在当前工作区新建运行 Claude Code 的终端，等待就绪后绑定受监督任务。使用环境配置的 Claude Code 启动命令，不切换为 Codex 或其他 Agent。当前版本命令示例：

```text
ORCA terminal create --worktree active --title "视频生成-Claude" --command "claude" --json
ORCA terminal wait --terminal <返回的终端句柄> --for tui-idle --timeout-ms 60000 --json
ORCA orchestration worker-start --spec-file <任务说明文件> --terminal <终端句柄> --worktree current --json
```

4. 保存任务、Dispatch 与终端句柄，按回执的下一步操作；成功交接后结束本回合，等待 Orca 唤醒，不通过循环读屏或轮询 worker 状态等待。需要沟通时使用 orchestration 消息，不重复向终端注入任务。
5. 创建或分派失败、结果不明时，按 Orca 恢复指南处理，不盲目新开终端、重发或提交。Claude Code 不可用时报告具体原因，不静默改为主 Agent 本地执行。

### Claude Code：执行与回报

任务说明中必须包含以下要求，确保加载本技能后进入执行部分，不递归分派：

> 你是本次视频任务的 Claude Code 执行终端。读取指定 05-scsp 技能，从“选择工作流”起执行，跳过“执行入口：Orca Claude Code 终端”；不得再开终端或转派任务。只处理本次授权的任务，沿用主 Agent 传入的已确认参数，不重复询问。缺必要信息时通过 orchestration ask 向主 Agent 提问并等待答复。使用本技能现有脚本完成预检、上传、单次提交、轮询和下载。已有 prompt_id 只恢复查询与下载，不能重复生成。按原规则记录账本、保留版本，失败如实回报，不自行重跑或生成下一段。完成后通过 worker_done 返回成功／失败／阻塞、prompt_id、实际工作流和参数、素材顺序、本地文件绝对路径；下载失败须附结果地址及恢复信息。

主 Agent 收到回报后，汇总实际结果并交付视频链接。终端启动和任务接收不代表生成成功；仅远端完成未下载时报告“待下载”，不报告本地交付完成。需要用户新决策时只询问尚未确认的内容，不自行批准换工作流、改时长或额外生成。


默认使用闹闹版 U00（`API-U00-闹闹版_s`），分辨率档位0.4MP，经面板 `/api/workflow/generate` 提交。默认显式传 `--workflow u00 --megapixels 0.4`。这里“闹闹0.4”指工作流加像素档位，不是另一个模型版本。

## 选择工作流

实际上传或提交前，执行端用本次采用稿和选定工作流做原有预检。逐项对照解析后的 Picture、Audio 和另传视频的实际顺序、文件路径、版本、用途及正文编号，检查文件可读、尾帧仍有效。核对正戏加站位尾镜、summary、末镜时码、脚本参数与实际工作流上限。确认本次授权覆盖组号、版本、工作流、时长、次数及素材使用。仅检查或写稿不上传。错序、缺件、超时、授权不明则停止对应组并说明差异，不私换图、不截短、不重投。

- 用户没有明确说明换工作流或档位时，直接沿用闹闹版U00、0.4MP，不再询问工作流选择，也不自动退回U06。
- 用户明确选择其他工作流、其他分辨率或后处理时才切换，后续沿用该次明确选择直到用户再次更改。
- 旧任务账本、机器上次执行记录、脚本名称以及主流程未获用户确认的默认值，都不构成换工作流授权。U06档位只在用户明确选择U06后询问。
- 本项目正戏设计 4–15 秒，需要站位引导的组按需追加 3 秒辅助全景，成稿总长上限 18 秒。闹闹版请求按最终 H3 提示词总长提交，不静默压回 15 秒，不删辅助尾镜；若提交无 `summary` 字段的 Base I2VA 提示词，须显式传整数 `--duration`。本次按用户要求不做在线兼容性检查或生成实测；实际服务若拒绝则报告原错误，先问用户，不自动换工作流或改时长。

执行终端缺少必要选项时通过 orchestration ask 交由主 Agent 询问用户；主 Agent 使用宿主可用的提问工具，默认项放第一个并标 Recommended。已明确选项不重复询问。

**仅当用户明确要求更换但未指定目标时**，询问选择其他生视频工作流、插帧或去字幕；明确选U06时进入其专用档位设置。默认生成不进入选择流程。

**第 2 步，选生视频工作流**：AskUserQuestion 每题最多 4 个选项，所以分两页问。

| 页 | 选项 |
|---|---|
| 第 1 页 | 闹闹版 U00（可传参考视频）、U22（单段高分辨率）、U08（两段采样）、更多 |
| 第 2 页 | U30（固定放大 ×1.5）、U06V9（单次采样参考生视频）、U0X（群主无限版） |

**第 3 步，选设置**：把该工作流的设置放进同一次 AskUserQuestion，每项一题。选项默认值放第一个，其余可选值让用户在 Other 里填。

宽高比的选项都是 `16:9`、`9:16`、`1:1`，Other 可填 `4:3`、`3:4`、`3:2`、`2:3`、`21:9`，参数是 `--aspect`。

| 工作流 | `--workflow` | 分辨率 `--megapixels`（第一项默认，其余见括号） | 其他设置 |
|---|---|---|---|
| 闹闹版 U00 | `u00` | 0.4、0.6、0.8、1.0（0.2、0.3、0.5、0.7、0.9） | 参考视频：不传 / 提供路径，`--video` |
| U22 | `u22` | 1.5、1.0、1.2、2.0（0.4–0.8） | 无 |
| U08 | `u08` | 第一段 0.4、0.6、0.8、1.0（0.2、0.3、0.5、0.7） | 第二段 `--megapixels2`：1.0、0.8、1.5、2.0（0.6、0.7、1.2）。两段宽高比由脚本保持一致 |
| U30 | `u30` | 0.7、0.5、0.8、1.0（0.3、0.4、0.6） | 无 |
| U06V9（单次采样参考生视频） | `u06v9` | 1.2、0.8、1.0、1.5（0.4–0.7、2.0） | 无 |
| U0X（群主无限版） | `u0x` | 2.0、1.5、1.2、1.0（0.4–0.8、0.9） | 风格预设 `--style 打斗/情绪/奇幻/…`（默认由 Agent 按场景自动判断）、旋钮 `--dial 名称=数值`（可重复，见 `references/U0X-节点说明.md`）、种子 `--seed`；参考视频 `--video` |
| 插帧 | `z10` | 不适用 | 只问倍率 `--multiplier`：2、2.5，不问宽高比。还需要源视频 `--video` |
| 去字幕 | `m19` | 不适用 | 只问帧率 `--force-rate`：24、30、60（1–240 的整数），不问宽高比。还需要源视频 `--video` |

- 时长从提示词summary读取；闹闹版U00本地参数允许1—18整数秒，U0X允许1—30整数秒（超过15秒会警告），其余面板工作流保持原有1—15秒限制。读不到或不是整数时询问，不自动截短；用 `--duration` 传入。源稿设计范围与生成参数范围分别管理。
- 二采或最终像素超过 1.5 MP 容易显存不足，用户选这类值时在选项说明里写明。U22 的默认值是 1.5。
- U00 的参考视频不写在上传顺序表里，用 `--video` 传，一次只跑一组。提示词里怎么称呼参考视频，文档没有写明，用户需要时先说明这一点。
- 本次用户要求不做兼容性检查，不运行 `workflows --check` 或在线探测；之后只有用户明确要求排查才做相应检查。

提示词格式和 U06 相同。各工作流的键名、接口细节见 `references/zealman/`（`workflows.md`、`api.md`、`prompt-format.md`），脚本的登记表在 `scripts/panel_workflows.py`。

```bash
# 列出全部工作流
python3 $S workflows
# 和当前机器核对工作流与键名（只读）
python3 $S workflows --check
# 生视频：先 dry-run，再正式跑
python3 $S run --workflow u22 --md "<提示词md>" --aspect 9:16 --megapixels 1.0 --dry-run
python3 $S run --workflow u22 --md "<提示词md>" --aspect 9:16 --megapixels 1.0
# 闹闹版带参考视频
python3 $S run --workflow u00 --md "<提示词md>" --video "<参考视频>"
# U0X 群主无限版：模板提交，风格预设（也可 --dial 单独覆盖）
python3 $S run --workflow u0x --md "<提示词md>" --megapixels 2 --style 打斗
python3 $S run --workflow u0x --md "<提示词md>" --style 情绪 --dial h3_dramatic_light=2.5
# 插帧、去字幕；多个视频用 --batch
python3 $S run --workflow z10 --video "<源视频>" --multiplier 2
python3 $S run --workflow m19 --batch "<视频1>" "<视频2>" --force-rate 24
```

当前工作流用不到的参数，脚本会直接报错，不会静默忽略。例如 `--preset`、`--seed` 只属于 U06，`--megapixels` 只属于面板工作流。

## U06 工作流

仅当用户明确选择U06时，使用其原始工作流：面板上的 `/U06-minimax_h3_lightX2v多图参考生视频V5.json`，本地存为 `references/U06-workflow-api.json`（两份节点一致，只有 #664 示例提示词省略）。

**U06 不走面板的 `/api/workflow/generate`**：那个接口只认面板登记过的工作流（`/api/workflow/list`），登记的 `API-U06-9图3音频-V5` 是另一个版本（#665 是填宽高的 WJILatentPreset、没有 #668 超分、不开放模型），它的 `_api_config.apiNames` 不认 `unet_name`、`clip_name`、`megapixels`、`resize_type.scale`。所以脚本直连 ComfyUI（用户 2026-10-23 选定）：

1. 素材：本地文件经 `POST /api/comfy/upload/file` 传到 ComfyUI input，拿回 `name`。
2. 改工作流：图N 填进第 N 个 LoadImage（#137、139、144、151、653、654、655、656、657 → #136 `ref_images.ref_image_{N-1}`）；音频N 填进 #719、720、721（经 #735、733、734 截 15 秒 → #136 `ref_audios.ref_audio_{N-1}`）；没用到的图／音频节点连同 #136 上的输入一起删；参考视频链（#638、659、660、736-744）删掉；#664 填提示词，#132 填时长，5 个选项直接写进 #620、#128、#665、#142、#668。
3. 提交：`POST /api/comfy/proxy/prompt`，body `{"prompt": <工作流>, "client_id": …}`。返回 `error` 或 `node_errors` 就报错。
4. 结果：轮询 `GET /api/comfy/proxy/history?max_items=64`（代理不转发 `/history/{prompt_id}`）里这个 prompt_id 的记录，取 #732 输出的视频，经 `/api/comfy/proxy/view?filename=…&type=output` 下载（失败退回 `/output/<文件名>`）。

分辨率用 `--resolution`。除下节 5 个选项和提示词、时长、素材外，其余节点参数照工作流 JSON 原样跑。

U06 的完整节点和固定值见 `references/U06-节点说明.md`（依据从面板导出的 `references/U06-workflow-api.json`）。用户问 U06 的参数、画质、超清、时长换算、或要看节点时读它。要点：

| 项 | 值 | 说明 |
|---|---|---|
| 分辨率 #665 | 16:9，`megapixels` 可选（JSON 原值 1.0 = 1344×768；脚本默认 0.2 = 608×352） | 只出 16:9 横屏 |
| 超清 #668 | RTX 视频超分，ULTRA，`resize_type.scale`（JSON 原值 2；脚本默认关，发 1） | 开：成片是所选分辨率的 2 倍；关：等于所选分辨率 |
| 时长 #131/#132 | `value` 秒 ×24 帧，补齐到 17 的倍数 + 5 | 15 秒 → 362 帧，成片比填的略长零点几秒 |
| 参考音频 #735/#733/#734 | 音频1/2/3 各只取前 15 秒 | 音色素材后面的部分不用 |
| 参考视频 #638/#659/#660 | 工作流里有 | 脚本暂不传参考视频，整条链删掉 |
| 模型 #620/#128 | 主模型、编码器可选（见下节） | 加速 LoRA #710（turbo_v4，0.75，#718 启用）固定 |
| 采样 #725/#728/#1311 | euler，beta，8 步 + 细化 2 步 | 不可调 |



### U06 提交前补齐档位

确定用 U06 后，沿用主流程或用户已明确的当前档位；缺失或失效时才用 AskUserQuestion 补问这 4 个选项（默认放第一个、标 Recommended）：

| 选项 | 脚本参数 | 组合 | 成片分辨率 |
|---|---|---|---|
| 默认 | `--preset default`（或不传） | 608x352，超清关；主模型、编码器、种子用下表默认 | 608x352 |
| 中档 | `--preset mid` | 1216x672，超清开；其余用下表默认 | 2432x1344 |
| 高档 | `--preset high` | 1344x768，超清开；其余用下表默认 | 2688x1536 |
| 逐项选 | 不传 `--preset`，改传下表的单项参数 | 按下表 5 个选项逐项问 | 按所选 |

- 选默认／中档／高档就直接跑，不再逐项问。
- 选逐项选时，再按下表逐项问；选项多于 4 个的，列默认和 2-3 个常用的，其余让用户在"Other"里填。
- `--preset` 和单项参数同时传时，单项参数覆盖档位里的同名项（如 `--preset high --seed 123`）。
- 主流程已传入用户确认的档位和参数，或用户在本次对话里已经选过档位时，后面各组沿用，不再重复问；用户换档或选项失效时再补齐。端点仍须是当前有效机器地址，不将记录中的旧端点视为永久有效。
- 账本 `u08_tasks.jsonl` 的 options 里记着 `preset`。

逐项选时的 5 个选项：

| 选项 | 脚本参数 | 默认 | 可选值 |
|---|---|---|---|
| #620 主模型 | `--unet` | `minimax_h3_ref2va_pruned_int8_convrot`（19.5G） | pruned_fp8_scaled（19.5G）、pruned_nvfp4（11.7G）、pruned_nvfp4_convrot_int8（18.7G）、pruned_w4a8_mixed（11G）、nvfp4_full（17.5G）、hybrid_fl2va_ref2va_b25-49-int8（19.5G）为推荐；pruned_bf16（37.5G）、int8_convrot、XUELUO_int8_convrot（31.7G）、nvfp4_mixed（22.8G）为可用；bf16（61.7G）显存可能不够。前缀都是 `minimax_h3_ref2va_`（hybrid 除外） |
| #128 编码器 | `--clip` | `qwen3vl_32b_minimax_h3_nvfp4_awq`（14.6G） | int4_convrot（13.9G，推荐）、int8_convrot（25.3G）、ultra_uncensored_heretic_int8_convrot（24.6G）为可用；bf16（48G）显存可能不够。前缀都是 `qwen3vl_32b_minimax_h3_` |
| #665 分辨率 | `--resolution` | `608x352`（0.2MP） | 608x352、736x416、864x480、960x544、1056x608、1152x640、1216x672、1280x736、1344x768、1376x768、1504x832、1664x928、1824x1024、1920x1088 |
| #142 种子 | `--seed` | `random`（随机） | `random`，或一个整数表示固定种子 |
| #668 超清 2× | `--superres` | `off` | `on` / `off` |

参数要传完整的名字（如 `--unet minimax_h3_ref2va_pruned_fp8_scaled`）。

**怎么写进去**：直接改工作流节点参数：#620 `unet_name`（`minimax/<选项>.safetensors`）、#128 `clip_name`（`<选项>.safetensors`）、#665 `aspect_ratio`（固定 `16:9 (Widescreen)`）+ `megapixels`（分辨率对应的数值）、#142 `seed`（随机时由脚本生成并记进账本）、#668 `resize_type.scale`（超清开 2、关 1）。跑完核对成片分辨率：超清关时应等于所选分辨率，开时是 2 倍。

## U0X 工作流（群主无限版）

U0X 是面板前端「MINIMAX-H3 群主无限版 U0X」页面，**不在 `/api/workflow/list` 的登记工作流里**，没有 `workflow_id` 可传。面板的做法是加载 `/API-U0X-K.json`、改好后整张 `workflow_template` POST 给 `/api/workflow/generate`（`source: "quick"`），再查 `/api/workflow/result`。脚本照同样方式提交，本地模板是 `references/U0X-workflow.json`（13 个节点，与面板文件一致）。**不要用 `source:"skill"`**：那是登记工作流（`workflow_id` + `input_values`）的通道，会按节点标题查注册表并报 422。

| 项 | 值 |
|---|---|
| 素材 | 9 图 + 1 视频 + 3 音频，全部写在 #138 的 `ref_*` 输入上；没给的键整条删掉 |
| 默认分辨率 | 2.0MP（上限 2MP；实际宽高由节点按宽高比和像素计算）；`--megapixels` 可选 0.2–2.0 |
| 时长 | #138 `seconds`，从提示词 summary 读；1–30 整数秒，超过 15 秒警告但不拦 |
| 种子 | #287，默认 666；`--seed random` 或固定整数 |
| 步数 | #277，固定 8 步 |
| 模型 | 面板固定（fl2va_pruned_int8 + qwen3vl int8 + turbo v4 LoRA），脚本不改 |
| 旋钮 | #288 的 30 个 dial，`--dial 名称=数值` 打开/调整；清单见 `references/U0X-节点说明.md` |

不传 `--dial` / `--style` 就是面板默认（`h3_motion 0.5`、`h3_blur_moving_edges_hook 1.5`）。

**老机器缺 Dials 节点时自动降级**（2026-11-18 在 `uu519552` 这台实测）：这台 ComfyUI 的 `object_info` 里没有 `ZealmanH3Dials`，提交会返回 422 `Node 'Zealman H3 Dials' not found`；面板自己的 U0X 页面走同一接口，同样会失败。脚本收到这个错会自动删掉 #288、把 #290 的 `model` 接回 #286 再提交，日志写「跳过旋钮节点（dials 不生效）」，账本 `options.dials_skipped=true`。要真正用旋钮，得让面板管理员升级 `/root/ComfyUI/custom_nodes/ComfyUI-ZealmanSealed`。

**风格由 Agent 自动判断，脚本只负责展开预设**（用户 2026-11-18 要求）：选 U0X 时，执行终端先读提示词（有 `docs/剧情分段.md` 也参考），判断这一段属于哪类场景，再用 `--style` 传入：

| 判断结果 | `--style` |
|---|---|
| 对白、日常、过场 | `none`（不加） |
| 情绪对峙、压迫感 | `情绪` |
| 打斗、追逐、动作 | `打斗` |
| 法术、能量、奇幻特效 | `奇幻` |
| 风暴、灾难 | `风暴` |
| 恐惧、惊悚 | `恐惧` |
| 冷酷反派 | `反派` |
| 回忆、旧年代 | `回忆` |
| 水墨、国风 | `水墨` |
| 迷梦、超现实 | `迷幻` |

判断为对白/日常就用 `--style none`，不要为了"有风格"硬加。生成前用一句话说明判断和实际旋钮值（如「按打斗戏加了 h3_motion=1.2、h3_impact_frame=4.5」），不必等确认；用户说不要加就改回 `none`。显式 `--dial` 会覆盖预设里的同名旋钮。预设值来自 `references/U0X-dials-参考.md` 的**作者推荐**，本项目尚未实测；跑完把结果记进那份文档的实测表。旋钮全表在 `references/U0X-节点说明.md`，用户问某个旋钮干什么时读它，不凭印象编。

账本 `mode` 是 `panel-template`，另记 `template`、`options`（时长、宽高比、像素、种子、步数、旋钮）；标题带 `-U0X`，如 `第17集 片段3_扫帚拦路-U0X-v3`。`workflows --check` 会核对这台机器还能不能拿到模板、节点槽位是否完整。

## 参数：端点

端点 `$endpoint` 是这次调用传入的机器地址，如 `https://uu519552-792665a3fe70.bjb2.seetacloud.com:8443`（用户贴整条 `.../api/workflow/generate` 也行，脚本会截到端口）。

- 用户这次给了端点就用它。没给时不用传 `--endpoint`，脚本会自动读取 `/01-qiangjiqi` 写入的 `当前端点.json`（同一 skills 目录下的 `01-qiangjiqi/autodl/当前端点.json`），文件里有多台机器时全部使用。
- 文件里没有端点时，提示用户先运行 `/01-qiangjiqi`。在控制台关机后文件不会马上更新，`status` 失败时也让用户运行 `/01-qiangjiqi` 同步。
- 每台机器重新开机后端点可能变，不要沿用以前对话或记忆里抄下的旧地址。
- 不能用 8188 端口。
- 多台机器并发：用 `--endpoints a,b,c`，每台各用它自己的端点，不能重复。

## 脚本

全部操作走 `scripts/u08.py`（Python 标准库，无依赖）。它已经按约定写死了键名和流程，不要自己另拼请求：

```bash
S=.agents/skills/05-scsp/scripts/u08.py

# 1. 先看机器状态（running 要为 true）
python3 $S --endpoint "$endpoint" status

# 2. 先 dry-run 看改过的节点值（不上传、不提交）
python3 $S --endpoint "$endpoint" run --md "第13集_随你/h3_提示词/01A_示例.md" --dry-run

# 3. 正式跑：检查 running → 上传素材 → 提交 ComfyUI → 每 1 分钟查一次 history（`--interval` 秒，默认 60） → 下载到本集 视频/
python3 $S --endpoint "$endpoint" run --md "<提示词md>"
```

生成可能持续数分钟。Claude Code 执行终端使用自身支持的后台任务或持续会话执行 `run` 并跟进脚本结果；每60秒查询视频结果由脚本负责。后台完成后读取输出，确认结果并向主 Agent 回报，不把进程启动当完成。

### 输入方式

- `--md <提示词文件>`：项目 `h3_提示词/*.md`。脚本读 `## 提示词` 下的 ```text 代码块作为 prompt（正文语言沿用已确认提示词），并按"上传顺序"表把 `Picture N` → 第 N 个 LoadImage、`Audio N` → 第 N 个 LoadAudio。按[项目产出目录规范](../../../项目产出目录规范.md)，素材路径先按提示词文件所在目录解析。新稿使用 `../资产/…` 和 `../参考帧/vN/…`。旧稿的普通相对路径才回查项目根及运行目录。只处理已核准的实际稿件，不按组号补齐缺号。只认带"上传顺序"表和"## 提示词"代码块的 H3 格式；旧集的"块"文件（一个文件多段）会报错，这时把要跑的那段提示词存成 txt，改用下一种方式。
- 或 `--prompt-file <txt>` + 按顺序重复 `--image 图1 --image 图2 …`、`--audio 音频1 …`。值是本地路径，或已上传到 ComfyUI input 的 name（不收公网 URL、data URI）。本地文件一律先上传。
- 其他：`--workflow-json`（默认 `references/U06-workflow-api.json`）、`--duration`（秒 → `value`；不传就读提示词 summary 里的 "N seconds"，与本组已确认提示词及生成与剪辑顺序表的总时长一致，不要求独立分镜表）、`--out`（结果目录，默认 md 所在集的 `视频/`）、`--name`（文件名前缀，默认取 md 文件名）。

### 多组并发

```bash
python3 $S --endpoints "https://机器A:8443,https://机器B:8443" run --batch A组.md B组.md C组.md
```

任务按端点列表轮流分到各台机器，同一台机器上串行、不同机器并发。`--batch` 下各组时长各自从自己的 summary 读取（别传 `--duration`，否则所有组都用同一个值）。

### 其他子命令

- `submit`：只入队，打印 `prompt_id`；不补写面板任务、账本只记半条（无 version、title），所以正常生成用 `run`
- `poll <prompt_id>`：查 ComfyUI history 直到完成并下载（中途断了可用它续上）。面板工作流的任务加 `--panel`，走 `/api/workflow/result` 和任务账本
- `free`：手动清显存。换工作流时脚本会自动清（见“约定”），手动 `free` 只在出现显存不足时使用。`POST /api/comfy/proxy/free`，默认 `{unload_models: true, free_memory: true}` 全清；加 `--keep-cache` 只卸模型、保留执行缓存（`free_memory: false`）
- `upload <file>`

### 绕过 VPN 直连（默认开）

macOS 上，若 seetacloud.com 子域解析到公网 IPv4，但系统到该地址的实际路由经过 utun，脚本也会尝试绑定默认物理网卡直连。此时直接使用系统解析值，不另查 DNS。证书仍按原域名校验，连接失败回退系统线路。需要遵循系统隧道时用全局参数 `--no-direct`。

面板工作流（U00 等）全部使用本地图片时，最多同时处理 4 张。对 SeetaCloud 面板上的 PNG、JPEG 和 WebP，先用本地内容摘要推算当前端点的输入文件名，通过 `/api/comfy/view` 发 `HEAD` 核对 `HTTP 200`、`Content-Length` 字节数与 `image/*` 类型（不下载整张原图）。核对一致就复用远端名，缺图、不一致或超时才传本地原文件。预检不联网。返回顺序按原表编号排列，和完成先后无关。可用 `--upload-workers 1` 顺序传图。遇断连、连接重置、断管或超时，仅重传受影响的图片一次。全部上传成功才提交，同一端点的视频任务仍串行，生成请求不自动重试。批量命令有失败项会返回非零状态，先查每项结果和账本，不整批重跑。

按实际日志报告进度。面板图片依次显示序号、大小、耗时和平均速度。准备素材或等待提交回执时不得称已入队，只有获得 prompt_id 才报告提交成功。排查慢上传先读日志和路由，不要同时再传一份大图测速。

本机代理软件开 TUN（fake-ip）时，端点被解析成 `198.18.x.x`，流量进隧道绕一圈，上传只剩几十 KB/s（实测 2.4MB 图：走 VPN 68.8 秒，直连 2.0 秒）。脚本遇到 fake-ip 就用阿里 DoH（223.5.5.5）查真实 IP，socket 绑默认物理网卡（macOS `IP_BOUND_IF`）直连，证书照常按域名校验；查不到、连不上都自动退回系统网络。日志会打一行"走 VPN（fake-ip），改为直连 <IP>（网卡 en0）"。全局参数 `--no-direct` 关掉。

## 结果

需要核片、排查穿帮或返修时，按[成片连续性排查](references/成片连续性排查.md)检查组内和跨视频接点。下载成功只确认文件到达。

- 每次提交、拿到结果地址、下载完成，都追加一行到结果目录下 `u08_tasks.jsonl`（含 mode=comfy-direct、workflow_json、endpoint、prompt_id、5 个选项含实际种子、结果 URL、本地文件）。结果 URL 拿到就先记下再下载。
- 版本号：账本里同名任务已记的最大 `version` 与提交次数（按 prompt_id 去重，失败、取消的也算）取大者，加 1 就是这次的 `-vN`，记进账本的 `version`、`title`。
- 面板补写：直连 ComfyUI 的任务在面板里只有素材和输出。结果出来后脚本 `PATCH /api/tasks/<prompt_id>`，标题写成 `<集号> <md文件名>-vN`（如 `第17集 A组_镜头1-3_隔桌施压-v5`），并补上提示词、5 个选项、时长、步数、加速 LoRA、素材名，面板详情页才能看到。补写失败只提示，不影响下载。
- `run` 下载的文件名是 `comfyui-` 加面板标题：`comfyui-<集号> <md文件名>-vN.<扩展名>`，末尾自动加视频分辨率（如 `comfyui-第17集 A组_镜头1-3_隔桌施压-v5_1216x704.mp4`）；`poll` 续下载时是 `comfyui-<--name>_<服务端文件名>`。前缀用来和 AutoDL（`autodl-api-`）、MiniMax 官方 API（`官方api-`）出的片区分开；面板标题不带前缀。都不覆盖已有文件。服务端输出名会递增，永远用当次结果里的地址。
- 面板工作流：账本 `mode` 是 `panel-api`，另记 `workflow_id`、`input_values`（不含提示词）和 `resolved_inputs`。版本号和 U06 共用一个序列，标题带工作流名，如 `第17集 片段3_扫帚拦路-U22-v3`，下载为 `comfyui-第17集 片段3_扫帚拦路-U22-v3_<分辨率>.mp4`。插帧、去字幕的结果默认存到源视频同目录，标题取源片名，如 `第17集 片段3_扫帚拦路-v2-插帧x2-v1`。脚本用 `resolved_inputs` 核对图序，对不上时打"注意"日志，把这条告诉用户。闹闹版的 `resolved_inputs` 只回显键名，这时只能确认键都被接收；图序靠账本 `input_values` 核对。
- 跑完返回视频实际路径、prompt_id、实际参数及下载结果。按接点计划在源片验收后由主流程调用 `tail-frame-capture`（源片带 3 秒站位尾镜用默认双帧模式，源片无尾镜仅需正戏末帧用 `--plot-only`）；本技能不自动截帧、不自行调用旧封装。只有远端成功但尚未下载时返回"待下载／下载失败"和恢复信息，不当作本地视频已完成，也不重复提交生成。
- **生成下一个视频前必须先问用户**（用户 2026-11-06 要求）：一个视频生成完、汇报结果后，用 AskUserQuestion 问用户是否生成下一个视频、生成哪个，用户同意后才提交。不能因为显卡空闲、并行计划写了“轮流跑”或“马上提交另一条链”就自动提交；返工重跑、换种子重跑、`--batch` 接着跑也一样。用户在同一句话里已经明确说了“生成完接着跑 X”的，按用户说的做。
- 下载先写临时文件，传输成功且非空后才发布正式文件名；中断不留下冒充完整视频的正式文件，现有版本不覆盖。

## 约定（脚本已遵守，手动排查时也要守）

- U06 直连的节点号固定，见上面"U06 工作流"一节；不改用面板登记的 `API-U06-9图3音频-V5`。
- 图1 → #137（`ref_image_0`），顺序错了照样能跑但画面会引用错图，所以先 dry-run 核对。有文件的从第 1 个节点起连续填，空位节点删掉，不留占位文件。面板工作流同样从 `ref_image_0` 起连续填。
- 提示词里不能引用没提供的 `<Picture N>` / `<Audio N>`（脚本会拦下）。
- 返回 prompt_id 只表示入队；执行出错时 history 里 `status_str` 为 error，脚本会报出 ComfyUI 的错误信息。
- 清显存（用户 2026-11-07 改定，替代 2026-10-31 的“跑任务前不清”）：同一台机器连续跑同一个工作流时不清，模型留在显存里，下一段直接用；换工作流时，`submit`、`run`、`--batch` 在提交前自动调用一次 `/api/comfy/proxy/free`（全清）。脚本在技能目录的 `机器工作流记录.json` 里按端点记下每台机器上次提交的工作流；工作流 ID 不同，或 U06 直连换了主模型、编码器，都算换；没有这台机器的记录（新开机、新端点）时也先清一次。清失败只提示，照常提交。加 `--no-auto-free` 关掉自动清。出现显存不足时再手动运行 `free` 子命令，然后重新提交，HTTP 200 只表示 ComfyUI 记下了清理标志，真正卸载在下一轮循环，不代表此刻显存已归零。
