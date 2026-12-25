"""Terjemahan teks Tutorial (Inggris dan Mandarin). Struktur sama dengan DATA/TABLE_TIPS di tutorial.py."""

NAMES = {
    "en": {"retur": "Return Registration", "pod": "Download POD", "print": "Print Waybill"},
    "zh": {"retur": "退件登记", "pod": "下载POD", "print": "打印面单"},
}
HEAD = {"en": "Tutorial", "zh": "教程"}

TIPS = {
    "en": ("Table tips", [
        ("Copy cells", "Click a cell, or drag the mouse to select several cells, then press Ctrl+C. Only the selected cells are copied and can be pasted straight into Excel. Click a column heading to select the whole column, Ctrl+A selects everything."),
        ("Resize columns", "Move the mouse to the divider line in the column heading until the cursor changes, then drag left or right like in Excel."),
        ("Enlarge the table", "The ☰ button next to the page title hides the left menu. The 'Hide cards' and 'Hide buttons' buttons on the right of the title move the table up so it is larger."),
    ]),
    "zh": ("表格技巧", [
        ("复制单元格", "单击一个单元格,或拖动鼠标选择多个单元格,然后按 Ctrl+C。只会复制所选单元格,可直接粘贴到 Excel。单击列标题可选择整列,Ctrl+A 全选。"),
        ("调整列宽", "把鼠标移到列标题之间的分隔线上,光标变化后向左或向右拖动,和 Excel 一样。"),
        ("放大表格", "页面标题旁的 ☰ 按钮可隐藏左侧菜单。标题右侧的“隐藏卡片”和“隐藏按钮”会把表格上移,使表格更大。"),
    ]),
}

DATA = {
"en": {
    "retur": {
        "intro": "The bot reads the waybill list from Excel, searches each one in J&T JMS, picks the return reason, uploads the POD photo and presses 'Save and Add' one by one.",
        "groups": [
            ("Preparation", [
                ("Prepare the Excel file", "Column A holds the waybill number (No. Waybill) and column B the return reason. If A1 holds a heading, data is read from row 2; if A1 already holds a waybill number, data is read from row 1. Empty rows are ignored and your original Excel file is never changed. Known reasons: 'Phone not answered or inactive' and 'Refuses DFOD / COD payment'. Reason pairs can be edited in Settings > Return Reasons."),
                ("Prepare the POD photos", "Put the photos in one folder. The file name must match the waybill exactly, e.g. JY2281623672.jpg or JY2281623672.jpeg. If both exist, .jpg is used. Photos are never modified."),
                ("Choose Excel and Folder", "Click 'Choose Excel' and then 'Choose Folder' and select the location. The last location is remembered."),
                ("Click Validate", "The app checks the Excel file and matches photos. Results appear in the table: NOT PROCESSED (ready), PHOTO NOT FOUND, EMPTY REASON, UNKNOWN REASON or DUPLICATE. Problem waybills are skipped during the run."),
            ]),
            ("Running the bot", [
                ("Open J&T Website", "Click 'Open J&T Website'. The app's own Chrome opens. Log in to your J&T account yourself (the app never stores usernames, passwords or OTP), then open the Return Registration page and leave it open."),
                ("Choose Speed", "Choose the speed at the top right of the list. Auto follows the website's response; Fast, Medium and Slow can be chosen if the connection is often slow."),
                ("Click Start", "The app offers a 5-waybill test first, recommended for first use. Then confirm to start."),
                ("The bot works", "For each waybill the bot fills No. Waybill, presses Search, checks the package information, picks the return reason, uploads the photo through Attachment Management and presses 'Save and Add'. SUCCESS is only given when the success notice appears and the form is empty again."),
                ("Pause, Resume, Stop", "Pause holds the run, Resume continues. Stop waits for the current waybill to finish. Kill Bot stops all bots (Registration, Download POD, Print Waybill)."),
            ]),
            ("When finished", [
                ("Retry Failed", "Click this button, tick the kinds of failure to repeat, then click Retry. Waybills already SUCCESSFUL are not touched, so there are no duplicate registrations. Waybills marked NEEDS CHECK may already be saved in JMS: check them in JMS first."),
                ("Create Report", "Click 'Create Report...' (or the Report menu on the left), choose the date and save. The result is an Excel file with a Summary sheet and a Waybill Details sheet."),
            ]),
        ],
        "notes": ("Important", [
            "Do not click or type in Chrome while the bot is working.",
            "JMS popups are recognised by how they look, in any language: a popup in the middle is closed with its red button at the bottom right, a notice at the top right with its 'Got it' button (never 'Detail'), and a rating popup only with the X. If a popup cannot be closed the bot stops with a clear message and does not fill anything behind it.",
            "The status CANNOT REGISTER RETURN means the package information did not appear. The form is cleared and the waybill is not saved. Check manually in another JMS menu; when it works, add it to Excel again.",
            "If the internet drops, the bot waits up to 5 minutes, does not resend the current waybill and asks you to check it in JMS first. The bot never presses Save repeatedly when the result is unclear.",
        ]),
    },
    "pod": {
        "intro": "The bot opens the POD WhatsApp group, searches each waybill number in 'Search Messages', then downloads the photo and saves it as <WAYBILL>.jpg.",
        "groups": [
            ("Preparation", [
                ("Prepare the waybill Excel", "A special Excel with only waybill numbers in column A (only column A is read). If A1 is a heading, reading starts at A2; if A1 is a waybill number, it starts at A1. Valid waybills: prefix JY, JX, JD, JO, JZ or JJ followed by 10 digits, or 10 digits starting with 13. Anything else is rejected as INVALID WAYBILL."),
                ("Choose Waybill Excel and Save Folder", "Click 'Choose Waybill Excel' and 'Choose Save Folder'. The folder can differ every time and the last location is remembered."),
                ("Click Check Excel", "The app reads the waybill list, marks DUPLICATE and invalid waybills, and marks ALREADY EXISTS when the photo is already in the folder (not downloaded again)."),
            ]),
            ("Running the bot", [
                ("Open WhatsApp Chrome", "Click 'Open WhatsApp Chrome'. Log in by scanning the QR code, then open the target POD group and leave it open."),
                ("Check WhatsApp", "Click 'Check WhatsApp' to make sure Chrome and the group are ready. The group is locked automatically at the first download so the wrong group is never used. Use 'Reset Group' to switch groups."),
                ("Click Start Download", "Choose 'Delay between waybills' (Fast / Normal / Slow), then click 'Start Download'. The bot opens the Search Messages panel, pastes the waybill, opens the result and downloads the photo."),
                ("Stop and Kill Bot", "Stop halts after the current waybill is done. Kill Bot stops all bots."),
            ]),
            ("Results and repair", [
                ("Status meanings", "DOWNLOADED: photo saved. ALREADY EXISTS: file already there. MESSAGE NOT FOUND: the waybill is not in the group or its photo was not uploaded yet. DOWNLOAD FAILED: the download failed. INVALID WAYBILL: wrong format. DUPLICATE: waybill listed twice in Excel."),
                ("Retry Failed", "Tick the kinds of failure to repeat. Waybills DOWNLOADED or ALREADY EXISTS are not processed again."),
                ("Export Report, Save Diagnostics", "'Export Report' creates an Excel file of the results. 'Save Diagnostics' and 'Save Photo Diagnostics' save check files if there is a problem and you want to send them to the developer."),
            ]),
        ],
        "notes": ("Important", [
            "The bot never clicks, types or presses Enter in the WhatsApp message box. It only types in the search box.",
            "Other people's chat content is not saved in logs or diagnostics.",
            "Do not use WhatsApp Web in that Chrome while the bot is working.",
            "A photo whose caption contains several waybills is copied into one file per waybill.",
        ]),
    },
    "print": {
        "intro": "The bot opens the Management Retur page in JMS, searches the waybill, ticks its row and prints the waybills one by one in Excel order.",
        "groups": [
            ("Preparation", [
                ("Prepare the waybill Excel", "Waybill numbers in column A (only column A is read). A1 heading: start at A2; A1 waybill: start at A1. Waybills are printed in Excel order."),
                ("Prepare the printer", "Make sure the printer is installed and selected in Windows, and the CLodop print plug-in is installed for JMS."),
                ("Choose Waybill Excel then Check Excel", "Click 'Choose Waybill Excel' then 'Check Excel' to read the list into the table."),
            ]),
            ("Running the bot", [
                ("Open J&T Website", "Click 'Open J&T Website', log in manually, then click 'Open Management Retur Page'."),
                ("Test run first", "Click 'Test Run (no print)'. The bot runs every step and stops at the preview without printing, so it is safe to check."),
                ("Calibrate Print Button", "If the Print AWB button is not found automatically, click 'Calibrate Print Button' and follow the instructions once."),
                ("Click Start Printing", "Choose 'Delay between waybills', then click 'Start Printing'. For each waybill the bot presses Print AWB, chooses Print in the Windows window and waits for the 'Print successful' notice."),
                ("Stop and Kill Bot", "Stop halts after the current waybill is done. Kill Bot stops all bots."),
            ]),
            ("Results and repair", [
                ("Status meanings", "PRINTED: success. TEST OK: test run succeeded without printing. NEEDS CHECK: result not certain, check the printer before repeating so it is not printed twice. AWB NOT FOUND: the waybill did not appear on the page."),
                ("Retry Failed", "Tick the kinds of failure to repeat. PRINTED waybills are not processed again."),
                ("Export Report", "Creates an Excel file of the printing results."),
            ]),
        ],
        "notes": ("Important", [
            "Do not click or press keys in JMS or in the print window while the bot is working.",
            "If NEEDS CHECK says 'may already be printed', check the paper in the printer first.",
            "JMS shuffles the row order when many waybills are searched at once, which is why the bot prints one by one.",
        ]),
    },
},
"zh": {
    "retur": {
        "intro": "机器人从 Excel 读取运单列表,在 J&T JMS 中逐个查询,选择退件原因,上传 POD 照片,然后逐个点击“保存并新增”。",
        "groups": [
            ("准备工作", [
                ("准备 Excel 文件", "A 列为运单号(No. Waybill),B 列为退件原因。若 A1 是标题,则从第 2 行开始读取;若 A1 已是运单号,则从第 1 行开始读取。空行会被忽略,原始 Excel 文件不会被修改。可识别的原因:“电话无人接听或停机”和“拒绝 DFOD / COD 付款”。原因对应关系可在 设置 > 退件原因 中调整。"),
                ("准备 POD 照片", "把照片放在同一个文件夹。文件名必须与运单号完全一致,例如 JY2281623672.jpg 或 JY2281623672.jpeg。两者都有时使用 .jpg。照片不会被修改。"),
                ("选择 Excel 和文件夹", "点击“选择 Excel”,再点击“选择文件夹”并指定位置。上次的位置会被记住。"),
                ("点击验证", "程序检查 Excel 并匹配照片。结果显示在表格中:未处理(就绪)、未找到照片、原因为空、原因无法识别或重复。有问题的运单在运行时会被跳过。"),
            ]),
            ("运行机器人", [
                ("打开 J&T 网站", "点击“打开 J&T 网站”。程序专用的 Chrome 会打开。请自己手动登录 J&T 账号(程序不会保存用户名、密码或验证码),然后打开退件登记页面并保持打开。"),
                ("选择速度", "在列表右上角选择速度。自动会根据网站响应调整;网络经常卡顿时可选择快、中、慢。"),
                ("点击开始处理", "程序会先建议试运行 5 个运单,首次使用建议这样做。然后确认开始。"),
                ("机器人工作中", "对每个运单,机器人填写运单号,点击查询,检查包裹信息,选择退件原因,通过附件管理上传照片,然后点击“保存并新增”。只有出现成功提示且表单恢复为空时才标记为成功。"),
                ("暂停、继续、停止", "暂停会暂时停住,继续会接着运行。停止会等当前运单完成。关闭机器人会停止所有机器人(退件登记、下载POD、打印面单)。"),
            ]),
            ("完成之后", [
                ("重试失败项", "点击此按钮,勾选要重试的失败类型,再点击重试。已成功的运单不会被处理,因此不会重复登记。状态为“需要检查”的运单可能已在 JMS 中保存,请先在 JMS 中检查。"),
                ("生成报告", "点击“生成报告...”(或左侧的报告菜单),选择日期并保存。结果是包含“汇总”和“运单明细”两个工作表的 Excel 文件。"),
            ]),
        ],
        "notes": ("重要", [
            "机器人工作时,请不要在 Chrome 中点击或输入。",
            "JMS 弹窗按外观识别,与语言无关:屏幕中间的弹窗点击右下角的红色按钮关闭;右上角的通知点击“知道了”按钮(绝不点“详情”);评分弹窗只点 X。如果弹窗无法关闭,机器人会停止并给出明确提示,不会在弹窗后面填写任何内容。",
            "状态“无法登记退件”表示没有出现包裹信息。表单会被清空,运单不会保存。请在 JMS 的其他菜单手动检查;可处理后再加入 Excel。",
            "如果网络中断,机器人最多等待 5 分钟,不会重新提交当前运单,并提示您先在 JMS 中检查。结果不明确时,机器人不会反复点击保存。",
        ]),
    },
    "pod": {
        "intro": "机器人打开 POD WhatsApp 群,在“搜索消息”中逐个搜索运单号,然后下载照片并保存为 <运单号>.jpg。",
        "groups": [
            ("准备工作", [
                ("准备运单 Excel", "专用 Excel,A 列只放运单号(只读取 A 列)。A1 是标题则从 A2 开始,A1 是运单号则从 A1 开始。有效运单:前缀 JY、JX、JD、JO、JZ 或 JJ 加 10 位数字,或以 13 开头的 10 位数字。其他格式会被标记为运单无效。"),
                ("选择运单 Excel 和保存文件夹", "点击“选择运单 Excel”和“选择保存文件夹”。文件夹每次可以不同,上次位置会被记住。"),
                ("点击检查 Excel", "程序读取运单列表,标记重复和无效运单,并在文件夹中已有照片时标记为已存在(不会重复下载)。"),
            ]),
            ("运行机器人", [
                ("打开 WhatsApp Chrome", "点击“打开 WhatsApp Chrome”。扫描二维码登录,然后打开目标 POD 群并保持打开。"),
                ("检查 WhatsApp", "点击“检查 WhatsApp”确认 Chrome 和群已就绪。第一次下载时会自动锁定群,避免选错群。需要换群时使用“重置群”。"),
                ("点击开始下载", "选择“运单间隔”(快 / 正常 / 慢),然后点击“开始下载”。机器人会打开搜索消息面板,粘贴运单号,打开结果并下载照片。"),
                ("停止和关闭机器人", "停止会在当前运单完成后停下。关闭机器人会停止所有机器人。"),
            ]),
            ("结果与修复", [
                ("状态含义", "已下载:照片已保存。已存在:文件已存在。未找到消息:群里没有该运单或照片尚未上传。下载失败:下载未成功。运单无效:格式错误。重复:Excel 中重复列出。"),
                ("重试失败项", "勾选要重试的失败类型。状态为已下载或已存在的运单不会再次处理。"),
                ("导出报告、保存诊断", "“导出报告”生成结果 Excel。“保存诊断”和“保存照片诊断”在出现问题时保存检查文件,以便发给开发者。"),
            ]),
        ],
        "notes": ("重要", [
            "机器人绝不会在 WhatsApp 消息输入框中点击、输入或按回车,只会在搜索框中输入。",
            "其他人的聊天内容不会保存在日志或诊断中。",
            "机器人工作时,请不要在该 Chrome 中使用 WhatsApp Web。",
            "说明文字中包含多个运单号的一张照片,会按每个运单复制成一个文件。",
        ]),
    },
    "print": {
        "intro": "机器人打开 JMS 的退件管理页面,搜索运单,勾选对应行,然后按 Excel 顺序逐个打印面单。",
        "groups": [
            ("准备工作", [
                ("准备运单 Excel", "运单号放在 A 列(只读取 A 列)。A1 是标题则从 A2 开始,A1 是运单号则从 A1 开始。面单按 Excel 中的顺序打印。"),
                ("准备打印机", "确认打印机已安装并在 Windows 中选好,且 JMS 的 CLodop 打印插件已安装。"),
                ("选择运单 Excel 再检查", "点击“选择运单 Excel”,再点击“检查 Excel”,把列表读入表格。"),
            ]),
            ("运行机器人", [
                ("打开 J&T 网站", "点击“打开 J&T 网站”,手动登录,然后点击“打开退件管理页面”。"),
                ("先试运行", "点击“试运行(不打印)”。机器人执行所有步骤并停在预览处,不会打印,检查很安全。"),
                ("校准打印按钮", "如果没有自动找到“打印 AWB”按钮,点击“校准打印按钮”并按提示操作一次即可。"),
                ("点击开始打印", "选择“运单间隔”,再点击“开始打印”。对每个运单,机器人点击打印 AWB,在 Windows 窗口中选择打印,然后等待“打印成功”提示。"),
                ("停止和关闭机器人", "停止会在当前运单完成后停下。关闭机器人会停止所有机器人。"),
            ]),
            ("结果与修复", [
                ("状态含义", "已打印:成功。试运行正常:试运行成功但未打印。需要检查:结果不确定,重试前请先检查打印机,以免重复打印。未找到运单:页面上没有出现该运单。"),
                ("重试失败项", "勾选要重试的失败类型。已打印的运单不会再次处理。"),
                ("导出报告", "生成打印结果的 Excel 文件。"),
            ]),
        ],
        "notes": ("重要", [
            "机器人工作时,请不要在 JMS 或打印窗口中点击或按键。",
            "如果“需要检查”提示“可能已打印”,请先检查打印机里的纸张。",
            "一次搜索很多运单时,JMS 会打乱行的顺序,所以机器人逐个打印。",
        ]),
    },
},
}
