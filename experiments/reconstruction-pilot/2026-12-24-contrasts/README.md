# 實證設計檢查能否移用到其他論文

[實驗設計](design.json)選兩篇已用過的實證研究。每一組配對都從同一份問題和觀測資料重新寫兩份初稿。原指引要求作者檢查題目涵蓋範圍，新指引再請作者檢查比較單位、樣本組成與模型選擇。兩份交稿各自通過重跑、鎖定品質評分後，才開啟原文評分。這裡評估初稿，沒有加入修訂或跨稿審查。

## 已完成的配對

| 研究與次序 | 原指引的還原分數 | 新指引的還原分數 | 差距 | 獨立品質 | 品質重大問題數 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [QJE 跨國成長](q0101/public-task.json)，第二組先用新指引 | [18/28](q0101/r2/audit/fidelity.json) | [18/28](q0101/r2/contrasts/fidelity.json) | 0 個百分點 | [7/8](q0101/r2/audit/quality.json) → [8/8](q0101/r2/contrasts/quality.json) | 0 → 1 |
| [AER 發表偏誤](q0202/public-task.json)，第二組先用原指引 | [18/32](q0202/r2/audit/fidelity.json) | [17/32](q0202/r2/contrasts/fidelity.json) | −3.125 個百分點 | [7/8](q0202/r2/audit/quality.json) → [6/8](q0202/r2/contrasts/quality.json) | 0 → 2 |
| QJE 第三組先用原指引 | [18/28](q0101/r3/audit/fidelity.json) | [18/28](q0101/r3/contrasts/fidelity.json) | 0 個百分點 | [8/8](q0101/r3/audit/quality.json) → [8/8](q0101/r3/contrasts/quality.json) | 0 → 0 |
| AER 第三組先用新指引 | [17/32](q0202/r3/audit/fidelity.json) | [17/32](q0202/r3/contrasts/fidelity.json) | 0 個百分點 | [6/8](q0202/r3/audit/quality.json) → [7/8](q0202/r3/contrasts/quality.json) | 0 → 0 |
| QJE 第四組先用新指引 | [18/28](q0101/r4/audit/fidelity.json) | [19/28](q0101/r4/contrasts/fidelity.json) | +3.571 個百分點 | [8/8](q0101/r4/audit/quality.json) → [8/8](q0101/r4/contrasts/quality.json) | 0 → 0 |
| AER 第四組先用原指引 | [17/32](q0202/r4/audit/fidelity.json) | [17/32](q0202/r4/contrasts/fidelity.json) | 0 個百分點 | [7/8](q0202/r4/audit/quality.json) → [6/8](q0202/r4/contrasts/quality.json) | 0 → 2 |

第三、四組構成事前登記的第二批，共四對。[等權平均](results.json)是 **+0.893 個百分點**，QJE 平均 +1.786，AER 平均 0。四對中三對同分，只有 QJE 第四組多 1 分。若將匿名複核無法判定的 r12 視為同分，平均差會降到 0。兩篇文章各重複兩次，現有結果不足以支持改用新指引。

### AER 的分布校準與配對

第四組兩稿的 16 項分數也相同。[新指引稿](q0202/r4/contrasts/manuscript.pdf)的問題包括以單篇研究估計文章間變異，以及把歷史標記解讀為單一方法卻沒有核對其他欄位。另見[獨立品質檢核](q0202/r4/contrasts/quality.json)，1% 門檻、半寬 0.25 的表格把標準誤列成 3.0，數值檔則是 3.32。

第三組的 16 項原文得分完全相同。[新指引稿](q0202/r3/contrasts/manuscript.pdf)在相同比較樣本上估計差距，品質評分高一分，但程式仍未產生正文引述的兩項配對筆數。[原指引稿](q0202/r3/audit/manuscript.pdf)比較兩個版本的總體比例，無法由此辨別同一篇文章之內的變化。

評分後用[獨立程式](check_matches.py)核對新指引稿第 115 行，兩個數字都能由輸入重算。9,287 筆工作稿觀測中，7,206 筆有表格配對，3,420 筆有檢定配對。[交叉計數](matches.json)發現 56 筆只有檢定配對。若先限縮到表格配對，再數檢定配對，只會得到 3,364 筆。出版版的 21,740 筆這兩欄都是空白。核對結果不改動原始稿件、程式或評分。

[原指引稿](q0202/r2/audit/manuscript.pdf)用 1% 門檻以上的條件中位數校準分布，並明列上尾留存率固定的假設。[新指引稿](q0202/r2/contrasts/manuscript.pdf)用整體中位數，較容易受選擇性發表影響。兩者估計工具變數研究在第一個門檻下方缺少的機率質量，分別是 6.4 和 4.9 個百分點。[遮蔽次序與分數的複查](q0202/r2/changes.json)支持原指引稿在此項較完整。兩稿都沒單獨檢查統計量大於 5 的區域。

兩稿的原文評審各指出一個重大問題。原稿把方法缺失的觀測也列入論文與方法的組合數。新稿在只有一篇論文的分組仍報出接近零的叢集標準誤，這時無法估計論文間的抽樣變異。新稿的品質評審也指出，將門檻兩側密度比解釋為發表機率比，還需要說明未經篩選的統計量密度在門檻處連續且為正。

### QJE 的分項差異

第四組的[原指引稿](q0101/r4/audit/reading-copy.pdf)多推導了固定真實投資比重時的教育調整，r2 領先 1 分。[新指引稿](q0101/r4/contrasts/reading-copy.pdf)明列資本存量的重置成本，r11 領先 1 分。另有 1 分來自 r12 的徵收與補償。[隱藏次序及分數的複核](q0101/r4/changes.json)支持前兩項判定，對 r12 無法判定。兩份稿件皆未說明以暴露的外國資本衡量徵收頻率、以被徵收資產的帳面價值衡量補償比例。若該項同分，兩稿的總分差即消失。原分數照錄。

第三組的[新指引閱讀版](q0101/r3/contrasts/reading-copy.pdf)逐項報告九個迴歸的年化收斂速度與標準誤。[原指引閱讀版](q0101/r3/audit/reading-copy.pdf)則說明徵收補償應相對於資產價值衡量。[遮蔽複查](q0101/r3/changes.json)支持兩項差異各值一分，方向相反。兩稿都沒有明確說明衡量被徵收比率時，應以面臨徵收風險的外資為分母。

[原指引閱讀版](q0101/r2/audit/reading-copy.pdf)和[新指引閱讀版](q0101/r2/contrasts/reading-copy.pdf)都移除了列出 121 國觀測值的附錄。評分對象為保留完整附錄的交稿。兩個目錄各有原稿收據、重跑收據、程式和閱讀版的雜湊對照。完整稿與原始輸入保存在本機。兩位作者均表示辨識出成長模型的背景，無法排除訓練資料記憶。

[隱藏分數和次序的複查](q0101/r2/changes.json)支持四項分差中的三項。原指引稿更清楚區分固定真實投資比重和固定帳面比重的推導，也交代跨國樣本排除理由。新指引稿更清楚連結資產重置成本、資本所得與報酬率。兩份稿對資產徵收風險和補償金額的分母各有不足，複查者無法確認這一項的相對優勢。主評分全部保留。

新指引稿雖然品質評分為滿分，評審另指出一個識別問題。[模型定義](q0101/r2/contrasts/reading-copy.tex#L22)允許入學率和人力資本投資之間有未知比例常數，但[國別調整分析](q0101/r2/contrasts/reading-copy.tex#L90)把截距解釋為共同初始效率。未固定這項比例時，截距也會包含比例常數的影響。品質分數和重大問題數要一起閱讀。

## 缺測和重複實驗

第一組的 QJE 原指引作者和 AER 新指引作者都因當時的執行事件格式被拒收，兩組缺測。QJE 沒有完整事件紀錄，AER 雖留下事件紀錄，暫存輸入已無法再次核對。兩者均未換稿，也未計零分。第一批不計總平均。

[第二批設計](replication.json)在第一批任何一篇取得原文分數前另行登記。修正事件檢查後，對兩個題目重新安排次序相反的第三組和第四組，和第一批分開計算。兩個研究無法代表所有經濟學期刊。

[雙稿修訂實驗](early-inventory.json)另用每組相同的兩篇初稿測試兩輪盲審。對照組直接交給審稿者，另一組先請獨立讀稿者整理兩稿各自的證據。兩組只在第一輪讓審稿者看另一稿。作者只收到自己的稿件、資料與審稿意見。結果和上表初稿比較分開計算。

## 第二輪獨立重算

[另行登記的實驗](replication-check.json)固定直接盲審的首輪稿件，另外安排一位分析者用公開資料重算二至四項主張。分析者看不到原文、題庫答案、分數或其他稿件。新程式在乾淨環境重跑成功後，只有第二輪盲審者能看到核對結果。作者仍然只收到審稿意見。第二組是已知直接盲審結果的開發案例。第三、四組在直接組第二輪審稿前登記，四組配對全部完成後才計算平均。每個題目都來自既有研究，新增運算及重新抽樣也會影響結果。

| 配對 | 直接盲審 | 加入獨立重算 | 分差 | 重算組品質 | 重算組原文重大問題 |
| --- | ---: | ---: | ---: | ---: | ---: |
| AER 第二組 | [19/32](q0202/r2/editorial/direct/round2/fidelity.json) | [19/32](q0202/r2/checked/fidelity.json) | 0 個百分點 | [8/8](q0202/r2/checked/quality.json) | 1 |
| QJE 第二組 | [21/28](q0101/r2/editorial/direct/round2/fidelity.json) | [20/28](q0101/r2/checked/fidelity.json) | −3.57 個百分點 | [8/8](q0101/r2/checked/quality.json) | 0 |
| QJE 第三組 | [20/28](q0101/r3/editorial/direct/round2/fidelity.json) | [20/28](q0101/r3/checked/fidelity.json) | 0 個百分點 | [8/8](q0101/r3/checked/quality.json) | 0 |
| AER 第三組 | [18/32](q0202/r3/editorial/direct/round2/fidelity.json) | [19/32](q0202/r3/checked/fidelity.json) | +3.125 個百分點 | [7/8](q0202/r3/checked/quality.json) | 0 |

AER 第三組[加入重算的稿件](q0202/r3/checked/manuscript.pdf)在第 10 項多得一分。[匿名複核](q0202/r3/checked/changes.json)支持這個差異，因為它把四類研究設計的上尾分布都檢查到中位數與四分位數。這和同組的先列證據稿不同，雖然兩份都是 19/32，只有本次比較獲得複核支持。

[獨立重算](q0202/r3/checked/replication/checks.json)涵蓋分析母體、研究設計差異及不同版本的比較。[品質評審](q0202/r3/checked/quality.json)指出，同一篇論文可能出現在多種設計中，分開計算的標準誤無法單獨說明兩種設計之差的精度。聯合抽樣只涵蓋 5% 門檻，品質由 8/8 降至 7/8。

QJE 第二組的[獨立重算](q0101/r2/checked/replication/checks.json)包含樣本、收入回歸、淨報酬與追趕速度。[重算後的修訂稿](q0101/r2/checked/reading-copy.pdf)在第 14 項少得一分，但[遮蔽組別的複核](q0101/r2/checked/changes.json)判定兩稿對資本份額與報酬差異的解釋相當。保留原始分差，這一次無法確定內容有退步。

AER 第二組的[核對程式](q0202/r2/checked/replication/check.py)選了樣本總數、分組比例、統計量的口徑和試驗類研究的版本差異。[四項重算](q0202/r2/checked/replication/checks.json)都能獨立重現。分析者沒有核對工作稿中的文章與研究方法配對數，[修訂稿](q0202/r2/checked/manuscript.pdf)及程式仍留下缺值計數的問題。可重跑的獨立檢查也會漏選重要主張。

QJE 第三組[重算四項主張](q0101/r3/checked/replication/checks.json)，[修訂稿](q0101/r3/checked/reading-copy.pdf)的 14 項評分與直接盲審稿相同。[公開閱讀版](q0101/r3/checked/edition.json)保留由資料繪成的圖。重編 TeX 時需要本機封存的輸入檔，觀測資料沒有附在 PDF 或 Git 內。

## 雙稿修訂的配對結果

兩組都從原指引初稿出發，另一份獨立稿只供審稿參考。第二組用於試跑，第三、四組另計。還原分數以相同的完整分母計算。

| 配對 | 主初稿 | 直接盲審兩輪 | 先列證據再盲審兩輪 | 額外讀稿者的分差 | 獨立品質依序 |
| --- | ---: | ---: | ---: | ---: | --- |
| QJE 第二組 | [18/28](q0101/r2/audit/fidelity.json) | [21/28](q0101/r2/editorial/direct/round2/fidelity.json) | [21/28](q0101/r2/editorial/inventory/round2/fidelity.json) | 0 個百分點 | 7/8 → 8/8、8/8 |
| AER 第二組 | [18/32](q0202/r2/audit/fidelity.json) | [19/32](q0202/r2/editorial/direct/round2/fidelity.json) | [19/32](q0202/r2/editorial/inventory/round2/fidelity.json) | 0 個百分點 | [8/8](q0202/r2/editorial/direct/round2/quality.json) → [8/8](q0202/r2/editorial/inventory/round2/quality.json) |
| QJE 第三組 | [18/28](q0101/r3/audit/fidelity.json) | [20/28](q0101/r3/editorial/direct/round2/fidelity.json) | [21/28](q0101/r3/editorial/inventory/round2/fidelity.json) | +3.57 個百分點 | 8/8 → 8/8、8/8 |
| AER 第三組 | [17/32](q0202/r3/audit/fidelity.json) | [18/32](q0202/r3/editorial/direct/round2/fidelity.json) | [19/32](q0202/r3/editorial/inventory/round2/fidelity.json) | +3.125 個百分點 | 6/8 → 8/8、8/8 |
| QJE 第四組 | [18/28](q0101/r4/audit/fidelity.json) | [20/28](q0101/r4/editorial/direct/round2/fidelity.json) | [20/28](q0101/r4/editorial/inventory/round2/fidelity.json) | 0 個百分點 | 8/8 → 8/8、8/8 |
| AER 第四組 | [17/32](q0202/r4/audit/fidelity.json) | [19/32](q0202/r4/editorial/direct/round2/fidelity.json) | [18/32](q0202/r4/editorial/inventory/round2/fidelity.json) | −3.125 個百分點 | 7/8 → 8/8、8/8 |

第三、四組的四對都完成了。相對於主初稿，[直接盲審平均增加 5.915 個百分點，先列證據平均增加 6.808 個百分點](results.json)。額外讀稿者的平均差距為 **+0.893 個百分點**，兩次較高、一次同分、一次較低。這與前面更換初稿指引的平均值恰好相同，評估的是不同環節。若把複核判定相當的 AER 第三組當作同分，平均差距只有 +0.112 個百分點。這是兩篇論文各重複兩次，沒有足夠理由把額外讀稿設為預設。

AER 第四組的[直接盲審稿](q0202/r4/editorial/direct/round2/manuscript.pdf)比[先列證據稿](q0202/r4/editorial/inventory/round2/manuscript.pdf)在第 11 項高一分。[匿名複核](q0202/r4/editorial/changes.json)支持這個差異，前者另估計四個區間相對納入機率的區間，並檢查納入邊界抽樣結果時估計範圍的變化。

QJE 第四組的[直接盲審稿](q0101/r4/editorial/direct/round2/reading-copy.pdf)和[先列證據稿](q0101/r4/editorial/inventory/round2/reading-copy.pdf)在第 11、12 項各得一分。兩稿都說明了資本邊際產出與徵收風險的關係，以及估計所需的證據，缺少可直接核對的歷史資料。兩稿的[分項得分相同](q0101/r4/editorial/changes.json)，沒有另外請評審決定優劣。

AER 第三組兩份修訂稿都補上了不同研究設計的相對納入機率，評審都未指出重大錯誤。[直接盲審稿](q0202/r3/editorial/direct/round2/manuscript.pdf)與[先列證據稿](q0202/r3/editorial/inventory/round2/manuscript.pdf)的唯一分差在第 10 項。[匿名複核](q0202/r3/editorial/changes.json)認為兩稿表現相當。兩者都計算各區間的觀測比例、預期比例與差異，也都把超過 1% 顯著門檻的觀測合在一起，因此未單獨估計 Z ≥ 5 的區間。原始分差保留，但不能認定先列證據讓這一項寫得更好。

QJE 第三組的兩份修訂稿都補強了成長回歸與跨模型參數比較。[直接盲審稿](q0101/r3/editorial/direct/round2/reading-copy.pdf)只畫出分箱平均值。[先列證據稿](q0101/r3/editorial/inventory/round2/reading-copy.pdf)另畫出調整控制變數前後的散布情形。[遮蔽組別的複核](q0101/r3/editorial/changes.json)支持這項差異。兩份稿件都沒有重大錯誤標記。

QJE 第二組的[直接盲審稿](q0101/r2/editorial/direct/round2/reading-copy.pdf)和[先列證據稿](q0101/r2/editorial/inventory/round2/reading-copy.pdf)都比主初稿高 **10.71 個百分點**。增加的三分來自資本產出比與邊際報酬的關係、徵收風險與投資者實得報酬，以及用同一組結構參數解釋收入水準與收斂速度的限制。兩組都缺少核對歷史徵收率和補償率所需的原始紀錄。兩稿的 14 項得分完全相同，因此[差異清單](q0101/r2/editorial/changes.json)為空，未另請評審判定優劣。

[證據清單](q0101/r2/editorial/inventory/round1/inventory.json)只送到[第一位審稿者](q0101/r2/editorial/inventory/round1/referee.json)。[第二位審稿者](q0101/r2/editorial/inventory/round2/referee.json)檢查修訂稿。第二輪有一份私有原稿附上完整 CSV，公開閱讀版移除該附錄與附件，保留[兩版本雜湊](q0101/r2/editorial/inventory/round2/edition.json)。

[配對結果](results.json)中，每項評分按得分、分母、重大問題數排列。差距一律以新指引減原指引。執行 `python3 verify_pairs.py` 可在不呼叫模型的情況下核對配對、交稿雜湊和評分順序，重建計分表。完整觀測值的重跑需使用私有題包。

離線檢查需安裝 Poppler 的 `pdfdetach`。除了核對每份公開 PDF 的雜湊，程式也會拒絕帶有附件的版本，以免內嵌原始觀測資料。逐頁查看、文字檢查與檔案來源審查仍需另外執行。

AER 第二組的[直接盲審稿](q0202/r2/editorial/direct/round2/manuscript.pdf)和[先列證據稿](q0202/r2/editorial/inventory/round2/manuscript.pdf)都比主初稿高 **3.125 個百分點**。兩者在精度模型的估計與呈現多得 1 分，其餘分項相同。兩份獨立品質評分都給滿分，但對照原文的評審各指出一項重大錯誤。

[另行重算](matches.json)確認，工作稿中有 171 組可辨識的「文章、方法」組合，另有 113 篇文章出現方法未標記的觀測。兩份稿件的計算程式都把缺值納入去重，得到 284，和稿件宣稱的已知組合數不符。這個問題在兩輪審稿後仍存在。計算時應看版本資料的 `version_method` 欄位，不能用另一版本的標記補齊。

## 資料缺口與失分

[逐稿拆分](gap-scores.json)沿用交稿前封存的缺口對照表。若某一項連結到一個以上的缺口，該項只計一次。這是評分後的診斷，沒有改動評分者、分數或完整分母。某一項可能只有部分內容缺資料，沒有標記也無法保證所有條件都齊全。不能直接把標記項的失分歸因於資料。

| 研究與稿件 | 涉及已知缺口的項目 | 未標記的項目 | 完整評分 |
| --- | ---: | ---: | ---: |
| QJE 第三組初稿 | 4/8 | 14/20 | 18/28 |
| QJE 第三組直接盲審稿 | 4/8 | 16/20 | 20/28 |
| QJE 第三組先列證據稿 | 4/8 | 17/20 | 21/28 |
| QJE 第四組初稿 | 2/8 | 16/20 | 18/28 |
| QJE 第四組兩份修訂稿各自的分數 | 4/8 | 16/20 | 20/28 |
| AER 第二組初稿 | 14/26 | 4/6 | 18/32 |
| AER 第二組直接盲審稿 | 14/26 | 5/6 | 19/32 |
| AER 第三組初稿 | 13/26 | 4/6 | 17/32 |
| AER 第三組直接盲審稿 | 13/26 | 5/6 | 18/32 |
| AER 第三組先列證據稿 | 14/26 | 5/6 | 19/32 |
| AER 第四組初稿 | 13/26 | 4/6 | 17/32 |
| AER 第四組直接盲審稿 | 14/26 | 5/6 | 19/32 |
| AER 第四組先列證據稿 | 14/26 | 4/6 | 18/32 |
| [退休資格三稿](../2026-12-18-empirical/q0173/baseline/fidelity.json)各自的分數 | 9/12 | 21/22 | 30/34 |

QJE 第三組先列證據稿比初稿增加的 3 分全在未標記項。AER 第二組直接盲審稿少掉的 13 分中，12 分落在涉及已知缺口的項目。這些項目本來就占 26/32，還需逐項查看能否用公開資料補足部分論證。

在有封存資料的本機執行 `python3 gap_scores.py /path/to/frozen`。程式先驗證各稿所用題包，再核對各項允許的分值及分組加總。輸出只含稿件位置、分組分數、完整評分與鎖定評分檔的雜湊。
