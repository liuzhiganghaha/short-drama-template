---
name: h3-prompt-writing
description: Write MiniMax H3 video generation prompts for T2VA, I2VA, FL2VA, L2VA, and Ref2VA. Use when rewriting multimodal requests into H3 prompt structures, composing integrated_multimodal_description, overall_soundscape, and non_diegetic_music, aligning keyframes, or defining reference labels for images, videos, and audio.
metadata:
  compatibility: Portable to any agent that can read local files — no external API calls, MiniMax Hub tools, or proprietary runtime required. The agents/openai.yaml file only adds optional ChatGPT/Codex UI metadata; it does not restrict the skill to OpenAI agents.
---

# H3 Prompt Writing

新版五节原镜的 Ref2VA 场稿须先核来源和本组依赖。只给执行块“对白核对”逐句分配新对白与音色。遇“后期核对”，屏显原字保留在画面或后期贴字，复听留出回贴时点且人物不重说。不要复制来源标记进提示词，也不能漏掉同镜其余新台词。

核对参考图和编写上传顺序表时，排除各输出目录下的 `.备份/原生图/` 及其子目录。递归搜索和核对已有路径时都检查实际文件位置，仅采用正式交付图。若只有备份，标明缺少交付图，不自动用备份顶替。

## 项目写作入口

按[项目产出目录规范](../../../项目产出目录规范.md)使用本集 `h3_提示词/组号_组名.md` 的登记路径，素材相对该提示词文件换算。依赖未核准只记入场稿，不生成占位文件。项目出词先读 `docs/场NN_H3最终导演思考.md` 的场头、总览、目标组完整分镜与前后接点。按源镜与组内时码区分连续子段，引用实际采用的素材和尾帧。下文的接戏卡指该组内容。没有新稿的旧场才沿用旧卡或完整分镜。缺少分组依据时由[连续性导演](../ai-video-continuity-director/SKILL.md)补对应场的交接信息，不凭整集导演稿自行分组。独立非项目请求仍按用户提供的素材写作。

保留导演决定的视听效果、表演节奏和剪辑关系，固定句以外的措辞自行组织。项目 Ref2VA 按[尾帧固定模板](../ai-video-continuity-director/references/分镜与交接模板.md)处理出向站位尾镜、入向全景图、剧情原图和白描。英文固定句用 `../ai-video-continuity-director/scripts/render_fixed.py` 填槽。遇到素材、接点变化只回核受影响部分。保存后用 `../ai-video-continuity-director/scripts/check_h3_prompt.py`（路径相对本技能），以实际读取的场文件作 `--input`、组号作 `--group`，按项目工作流校验并对照导演原意。已由连续性导演执行的检查无需重复。

按场头清单解析目标组“使用素材”，核对每镜和分段出现范围。将去重后的实图、音频和所需尾帧编成唯一上传表，每组最多 9 张图、3 段音频。无图描述按画框转写，不占槽位。勘景图不传，未解决的缺件不虚构。导演的内部编号不能带入模型正文。旧稿已有上传表则核准后复用。

## Workflow

1. Identify the input mode: T2VA, I2VA, FL2VA, L2VA, or full-reference Ref2VA.
2. For base text/keyframe modes, read `references/base-en.txt` and follow its final prompt structure.
3. For full-reference mode, read `references/ref-en.txt` and follow its six-section rewrite format.
4. Preserve the exact field names, section order, labels, and timing notation from the selected guide.
5. 有画外人声时，即使是 Ref2VA 也读取 `references/base-en.txt` §4.4 和 `references/ref-en.txt` §5.3–5.4。按输入选择的声音呈现方式执行。**中文正文模式下严格收紧中英混写边界**：① **画内人物自己开口必须全程用干净中文**写明音色绑定、发声声学与闭唇收尾（如 `<Subject 2> (S1) 用 <Audio 1> 的音色，低声平速说：<d>[Chinese] 原台词</d> 说完自然闭唇`），**严禁在画内对白里混拼英文 `says ... / She closes her lips...` 碎片**；② **仅当同镜画内可见人物面部/口部且由画外发声时**，才采用实测稳固的**「原生英文整句闭唇锁」**——发声与闭唇控制整句必须写成**完整独立的 H3 原生英文句**（句号独立起止，绝不拿中文主语硬拼 `says in an off-screen voiceover`）：`An off-screen <role/gender> (S1), using the voice timbre referenced from <Audio N> <sound source & pace>, says in an off-screen voiceover: <d>[Chinese] 原台词</d> while <Subject M>'s lips remain completely closed.`（有参考音频时当镜显式绑定 `<Audio N>`；无参考音频的纯文字旁白省略 `<Audio N>`）；③ 若画外长台词包含完整句末自然气口（`？/。/！`；约 18 字以上建议复核），优先在自然句末拆为 2+ 紧连短 `<d>`（拼接后 100% 保留原词原标点顺序，镜内不加 `<scenetrans>`），**续句改用定冠词 `The off-screen <role/gender> (S1)`**（不重复 `An`）并重申 `<Audio N>` 与 `while <Subject M>'s lips remain completely closed.`（单短句或仅逗号需一口说完时不硬拆）；④ `subject_definitions` 只留身份与外貌（删去「绝不开口发声/本段全程沉默」等全局声明），中文动作正向写「保持双唇轻合、下颌放松」，清除「绝不开口说话」等反向强否定词；⑤ `overall_soundscape` 严格遵循 `base-en.txt §4.6` 与 `ref-en.txt §6`，只写环境底噪、物理细响与非语言人声，**绝不复述人物台词或画外音内容**（纯手部/道具不露脸特写豁免闭唇句）。前置输入提供「成稿固定台词块」时，将该块原样写进指定镜头，并在交付前检查正式复制区，发现遗漏或改写就修正。
6. 有导演交接稿时沿用已核准的前序依据和起止状态。同一上下文已核且仍可见、版本未变的材料无需重复读取。独立调用、交接缺项或资料更新时，补读相关的紧邻前两组、最近同场景同机位、最近确立人物和道具位置朝向的正式稿（**真源优先级：已定稿或用户直接改过的正式提示词 + 最新尾帧图 > 旧接戏卡 > 早期导演思考，严禁拿旧卡抄回覆盖用户的直接修改**），逐项核对场景结构、人物站位朝向、道具/载具位置与朝向贴靠地标、开合亮灭及光声接点。以原稿、核准场景底图和当前机位为准处理差异：**场景底图视为绝对不可拆改的实景片场（严禁改陈设或添造不存在的家具/架子），按当前机位真实能看见什么就只写什么**；把仍适用的物理状态按当前机位准确落笔，素材标签按本组编号绑定。每段及段内每镜均按下列规则写起幅，沿用各模式原有字段和模板。
   - **先还原现场。** 用固定地标、主体间距和到地标的距离定位，优先写“离门半步”等物理关系。核对动作线、机位在哪一侧、人物自身左右、支撑与接触。换角度后按新机位重新判断画面左右，人物的实际位置和持物手不能跟着镜头改变。
   - **每镜先给一张能定格的画面。** 包括跨组 `[Shot 1]` 和组内 `[Shot 2]+`。在镜头正文开头直接写从哪里看，画左、中、右及前后景有什么，谁遮住谁。身体朝向、脸和视线落点分开写。交代可见的地标与间距、着地或倚靠处、哪只手接触什么、动作停在哪一拍。再写第一个新变化。续拍从实际剪点起笔，不重演起步、靠近、俯身或交接，不用“承接上镜”代替画面。
   - **关键对象在正确位置入画。** 首拍需要看清或立即互动的角色、怪物、道具、车辆、武器和关键地标从首帧就可见。特写裁掉、遮挡、未入场或待揭示的部分留在现场记录中，按最近有效状态和经过时间推到首次可见的一拍。不得为补全画面提前露底、凭空换手或把画外对象塞进特写。
   - **跨切复核方向。** 动作戏锁住双方画面左右和运动方向，转向或换位须有可见过程。对话机位留在轴线同侧，核对正反打视线的对象、左右与俯仰。未经用户明确要求，不用空镜开场或开组。对话不越轴，除非用户明确要方向反转带来的迷失感。若旧稿与这些要求冲突，指出具体镜号并回到导演设计修正，保留无关镜头，不擅自改写已锁定的镜头。
7. **转译保真、音色/多音字与模板锁定**：
   - **先锁上传表与模板原文**：先敲定最终上传顺序表再统一按 `<Picture 1..N>` 写六段正文（Ref2VA 采用稳定追加槽位：场景/人物/道具固定在前，`_剧情尾帧.png` 追加在资产图后作 `<Picture M>`，`_全景尾帧.png` 放最后一张作 `<Picture N>`，仅 Base I2VA 单图首帧占 `Picture 1`，避免返修重排串号）；前置输入指定了 `_剧情尾帧.png`（模板 2B）或 `_全景尾帧.png`（模板 2）的固定模板时，**只替换占位槽，严禁擅自改写模板句**（且须按实图核对填写）。
   - **输入防火墙与首轮保真（严禁读核查稿与提前降级）**：**绝不读取 `docs/场NN_导演思考与核查.md` 或 `docs/tmp/` 草稿**（防止淘汰候选案与心理分析词污染生成正文）；对已确认的导演镜头（含完整 360° 闭合环绕、用户明确要求的越轴反转、连续动作/亲密互动、全景对白、高密度快切）第一轮一律按物理几何与时间顺序忠实高保真转译，绝不擅自缩角、拆镜或提前降级。
   - **场景中的活动**：按接戏卡把可见的背景活动、起始位置和声音写进已有字段，沿用本组语言和参考编号，不加固定后缀或独立群演栏。场景图约束空间与外观；动作以本组已核实起点为准，直接写“白衬衫服务员已在窗边第二桌旁，俯身放下托盘”，不写“接上一镜”，不把她复制到吧台。已离开的人不重现。人物各忙各事，动作错开，可停顿；无事件不齐看主演或摄影机。计划遮挡写明进入、遮住和让开的时机。特写只保留虚化活动和远近声，背景交谈不可辨词，不增对白。已清场时排除额外顾客、工作人员及其人声，保留剧情人物。车辆、风和物件动态按实际可见和可听内容写。

   - **连读正戏末镜和下一组首镜**。同一时刻换机位时，首句用新画框内可见的姿态、视线或接触承接上组，再写第一个新动作。完成的动作写成持续状态，未完成的从切点续写。局部镜头只写可见部分，人物重新入画时接上原有状态。交稿前只读两段正文，若必须假想人物先退回原位才能接上，修正起幅；卡片与核准参考冲突时回报具体差异。按导演明确指定的回放、重叠或时间跳跃处理例外。

   - **跨过画外段落接戏**。组内或跨组再次入画时，把承接状态写在可见的第一拍。例：摘眼罩后切天空，再回人物可写“她仰着脸，双眼露出，左掌在胸前托着松开的眼罩，手指慢慢收紧”。天空镜不补画外人物。若靠运动接切，写明画面里什么正往哪边掠过、何时减速停住。

   - **还原导演选定的摄影。** 项目有同场人物状态表时按执行镜号核定现场与画外变化。取景、虚实和揭示时机按最终导演稿。把五节原镜合成当前镜的正文，Ref2VA 用 `detailed_description`，基础模式用 `integrated_multimodal_description`。交代景别、机位、构图、所选焦段带来的视场和光色，明确哪一处清晰、前后景能辨到哪一步。已有数值可保留作取景参考，未指定不补造精确毫米数或光圈，不增技术字段。
   - **按动作和声音交接焦点。** 写明清晰处保持、跟随或转移的时机、速度、起止对象、退虚和落幅。将移焦与变焦、机身推拉、人物靠近分开，固定取景也可以改变合焦距离。只改变注意力时不擅加光学变化。切段不重放前半程。启用项目剧情帧模板 2B 时，主体定义与首镜起句沿用同一镜头和视向描述，站位尾镜参数不带入正戏。复读实际镜头正文，确认表演、调度、光色、声音和剪点不因精简而遗失。
   - **单独读每镜起幅。** 遮住后文，能否确定画内人物和关键物件的位置、视线及接触？再接前镜末拍检查。若仍能读出两种相反站位，用当前机位能看见的地标、同伴或接触点消除歧义。走位写到切点为止，保留眼先动、身未转等差别。精简时先删重复陈设，不删决定走位、遮挡与落点的词，不另交状态表。

   - **让关键变化可辨**。用可见参照交代谁动、什么仍在原处，保留声画先后、上一镜的视觉落点和下一镜首先显出的目标。相似道具按已核外观、持有人与本组编号区分。精简时保住这些区别，隐藏物不强行入画。把效果写成动作与画面，检查说明留在正文外。
   - **从卡中提炼镜头正文**。先找这一镜观众必须看懂的变化，再按发生顺序串起触发、行动和结果。守住原台词及归属、动作因果、道具去向、接戏状态和已定视听设计。把关系落实到能看见的选择，尤其保留开口后仍在持续的照顾、防备或回避。同一动作兼具表演和接戏作用时，在发生处写清一次，后续只交代变化。合并同义反应，删心理解释、审核过程、重复陈设和无效修饰。沿用必填格式、固定块和必要时码，不逐条搬运卡片或硬限字数。

   - **表演转写**：按接戏卡保留说话者与听者的同步关系。写清在什么字、声音或动作出现时，原有的视线、表情、呼吸或手上动作怎样延续或改变。比如“听到‘跟谁’才抬眼”须对齐原对白中的这两个字，不能提前到句首，也不把提示里的引词另生成一句对白。保留已定重音、停顿和无意流露的小动作，跨镜续接上一刻。只写可执行的行为与声音，不添加心理前因、任务独白或额外微表情，不用情绪标签替代具体演法。
   - **多人对白按发生顺序写进每个正戏镜头**。沿用接戏卡逐句安排的语速、气口和收尾，在对应台词旁写自然读法，估时算式与风险提示留在卡内。若时码容不下原定读法，向连续性导演报告具体句子与秒差，不擅自加速或删词。每次换人，把说话人、音色、这一句的读法贴近对应 `<d>`，把听者的可见回应放在触发它的字句或动作旁。重复句可在同一台词块前分别说明两次的力度、快慢和停顿，原文、标点与固定块保持不变。先答后扶、边递边听等关系明确写出，不把抢答隔在长段服装和道具说明之后。同一人转为听者时只在相应时段收口。主角保留从起势到收住的表情和肢体变化，每位次要入镜角色保留简短演法，群演合写。声音在画外、人物只露局部时尊重可见范围。站位尾镜单独执行静止模板。
   - **交稿前只读模型实际收到的镜头正文**。按台词顺序核对谁开口、对谁、怎样说、谁听到哪里才动；再按人物回读其入画至出画的连续行为。表演若只留在卡片、备注、主体定义或声场概述里，补回对应镜头。检查转向第三人后，原有接触是否无故中断，道具是否跳到另一人手中。复读时若抢答可能被理解为提前开口，明确接在哪句末尾。关键动作仍挤在一起时，向连续性导演指出具体冲突和可用切口，保留原定先后与表演强度。
   - **正文权重分层、动势切点保真与反“干脆硬切”惯性（对齐 `ref-en.txt §5.3`）**：`subject_definitions` 完整定义人物全身穿搭与全屋陈设；`retention_analysis` 每条用 1 句扼要列出保留的核心特征；`detailed_description` 仅在重要 `<Subject N>` 首次清晰出场的那一镜带出当前画框内实际可见的关键参考特征，后续镜头（`[Shot 2]+`）不再重新定义或重复粘贴全屋陈设与全套穿搭（只用极简识别短语带过），把主要篇幅留给表演起态→微变→收住、运镜起停、物理触点与声画节奏；**除 3 秒站位尾镜与确需冲击反差的转折点外，正戏 `[Shot 2]+` 严禁机械套用“干脆硬切至…”**，必须原样保留前置设计的动作 1/2 中段动作匹配切、视线摇移、纵深移焦、短弧/环绕滑移、遮挡滑切、镜面反射与 `<scenetrans>` 跨镜声桥，绝不偷偷降级回“固定/微推＋硬切”或顺手补成“停稳重起”。
   - **画内音色显式绑定与高危多音字替读**：凡绑定了说话人音色 `<Audio N>`，无论画内开口还是画外音，发声当镜均显式引用对应 `<Audio N>` 防音色漂移（中文正文模式下，**画内开口用干净中文写 `用 <Audio N> 的音色`**，严禁夹入英文 `says ... / closes her lips` 碎片；仅画内露脸画外音整句用英文 `using the voice timbre referenced from <Audio N>`）；写前扫高危多音字/多音姓氏，禁在 `<d>` 内塞拼音括号，仅在 `<d>` 内用同声调唯一音常用字替读（如 `行内`→`航内`、`盛汤`→`成汤`），并在复制区外附「原词/字幕对照」。

## Base Modes

- T2VA: build the full audiovisual timeline from text.
- I2VA: start from the first frame and develop forward from it.
- FL2VA: describe the continuous path between the first and last frames.
- L2VA: infer a plausible opening and converge to the supplied last frame.

Use `integrated_multimodal_description`, `overall_soundscape`, and `non_diegetic_music` in the order shown in `references/base-en.txt`.

## Full-Reference Mode

Ref2VA rewrites use `subject_definitions`, `summary`, `retention_analysis`, `detailed_description`, `overall_soundscape`, and `non_diegetic_music` in that order. Reference labels stay consistent across all sections.

**Ref2VA 影像质感。** 在 `detailed_description` 开头、`[Shot 1]` 之前，结合导演意图、接戏卡和实际参考素材，将整组共用的摄影风格、滤镜氛围与调色方向写成具体可见的画面效果。随剧情发生的光影、色彩和摄影变化写在对应镜头内。具体选材、措辞与篇幅由 Writing 自主决定。

Read `references/ref-en.txt` for label rules, retention analysis, and complete examples.

## Output Rules

- 默认用中文写各字段的描述，用户明确指定其他语言时按其要求。中文模式下，各字段中的画面、运镜、表演、声场、参考用途以及**画内角色正常开口的发声与闭唇描述都用干净中文**（严禁把画内对白写成中英碎片拼接句）。该语言要求优先于参考指南中的英文正文要求。字段名、顺序、镜头与引用标签、时码、说话人编号、语种标签、任务类型、保留状态、`N/A`、关键帧首行控制指令，以及**仅限画内露口部时的完整画外音与闭唇控制英文整句**（`An/The off-screen ... (S1), ..., says in an off-screen voiceover: <d>...</d> while <Subject N>'s lips remain completely closed.`）均按原生英文整句照录。对白、歌词与画面可见文字保留原文。
- Describe each shot by composition, subjects, environment, actions, camera, sound, and the exact point where referenced content appears.
- Avoid plot summaries, unresolved reference labels, and timing that does not match the requested duration.
- 整组总时长（文件头与 `summary:` 换行后的第一行）一律写整数秒并向上取整，例如 13.4 秒写成 14 秒；内部关键时码可保留小数，但不得超过总时长。Ref2VA 须保持 `summary:` 单独成行后再换行写时长，输出成项目 `h3_提示词/*.md` 时上传顺序表写裸标签 `Picture 1` / `Audio 1` 与相对路径 `../资产/...` 以兼容 `05-scsp/scripts/u08.py`。
## Tips for Better Results
- Always match the total duration of the description to the requested video length (4–15 integer seconds; up to 18 integer seconds when the active workflow supports 18s and the clip ends with a 3-second static high-angle wide staging tail shot; stay within 15s on 15s-capped workflows).
- Keep reference labels consistent (e.g. `<Picture 1>`, `<Video 1>`, `<Audio 1>`) across every section.
- Prefer concrete visual and audio details over abstract words like "cinematic" or "beautiful".
- When using keyframes (I2VA / FL2VA / L2VA), clearly state how the first and/or last frame connects to the timeline.
