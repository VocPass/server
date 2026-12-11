# 五專與新校務系統串接（v11～v15）

2026-12 依 PocketBase `apply` 申請新增。各版本回應都遵循 demo：`{"code": 200, "message": "Success.", "data": ...}`，所有查詢需要 `school_name` 與登入後的 `Cookie` 標頭。

## 五專標記

`school.json` 新增選填欄位 `type`。五專（含大學的五專部）設為 `"junior_college"`，App 可據此顯示一～五年級；未設定代表高中職。`semester_scores` 的 `semester` 在 v13～v15 接受 1～5。

| 設定名稱 | 版本 | type | 系統 |
| --- | --- | --- | --- |
| `育英醫專` | v11 | junior_college | 天方科技 JSP 版 skyweb |
| `新興高中(桃園)` | v12 | — | 學校自建 ASP 學生系統 |
| `亞東科大` | v13 | junior_college | 亞東科技大學個人入口網站 Portal |
| `康寧大學(五專部)` | v14 | junior_college | 康寧大學學生資訊服務系統（ASP.NET） |
| `樹人醫專` | v15 | junior_college | 漢龍資訊 ASP.NET MVC 校務系統 |

## 五專展示學校

`Cool College`（vision `demo5`，`type: junior_college`）對應 `/api/demo5/*`，固定回傳 `demo/junior_college/` 的資料，用來測試 App 的五專顯示：

- 展示學生為護理科三年級：`semester_scores` 的 `semester=1～3` 有資料，4、5 回 404（尚無資料）。
- `exam_menu` 有三次期中考，`exam_results` 用 GET 並帶 `exam`（選單的 url，例如 `115:1:1`），與 v10～v15 相同。
- 課表含早自習（`早`）、午休（`午`）、星期六的節次，缺曠含 `早` 節次與 `生理` 假別。
- 模擬登入與 demo 相同：`GET /api/demo5/login` 顯示登入頁，送出後回傳 `done` 與 `sessionid` cookie。

## v11 天方科技 JSP 版

大專常見的 `ag_pro/ak_pro` skyweb（台北市立大學、臺北城市科大也是同一家族，尚未上線）。伺服器狀態綁在 `JSESSIONID`，閒置數分鐘即失效。

- `fnc.jsp`（`fncid=AK010`）回傳自動送出的表單，`arg01`、`arg02` 是目前學年度與學期；session 失效時改為導向 `recheck.html`，回 403。
- 年級取自目前學期獎懲頁的班級名稱（例如「護理科四年級」），往前推算學生就讀過的學年度。
- 獎懲 `ak010.jsp`、缺曠 `ak002_01.jsp` 逐學期查詢；缺曠的日期區間也會過濾結果，送出整個學年度。
- 課表 `ag222.jsp` 解析週課表格子（科目、教師、教室、時間）。
- 成績只提供 PDF（字型為自訂編碼，無法抽出文字），`exam_*`、`semester_scores` 回 404。

## v12 新興高中（桃園）

`StuAwd.asp`、`StuAtnd.asp` 分頁（`pageNo`），全部頁面合併。頁面 `<tr>` 未閉合，逐列切開解析。缺曠格子為代碼（例如「Ｓ」），頁面沒有對照表，原樣輸出半形代碼。系統沒有成績，`exam_*`、`semester_scores` 回 404。逾時頁面只有提示腳本，回 403。

## v13 亞東科大 Portal

App 登入帳號為學號（不含 `@mail...`）。課表格子的 id 為 `COSTIME_{星期}{節次}_{cos_sn}`（星期 7 為日），完整課名取自同頁側欄的 `cos_sn` 連結。獎懲以 2000/01/01～2099/12/31 查詢全部。成績來自歷年學業成績，期中成績做為 `exam_menu`（url 為學期代碼，例如 `1151`），學期成績依最早學年度為一年級。未登入時只回傳「請先登入」腳本，以頁面是否有「登出」判斷。

## v14 康寧大學

學校主機只提供 `ECDHE-RSA-AES256-SHA` 等舊式加密套件，Python 預設清單不含，因此使用 `DEFAULT@SECLEVEL=1` 的 SSL context；`/ping` 也因此另走 v14 的檢查。未登入時頁面仍回傳空白表單，以 `MainMenu.aspx` 的 `stdno` 是否有值判斷。獎懲、缺曠需 ASP.NET postback，把起始學期設為最早的選項。期中成績只有本學期，學期代碼取自主選單文字。

## v15 樹人醫專（漢龍資訊）

- 登入 cookie `ufszmc` 的值含 `= & %`，交給 aiohttp cookie jar 會被加上引號而失去身份，因此原樣轉送 App 的 Cookie 標頭，學校新設定的 cookie 再附加。
- 表單需要 `__RequestVerificationToken`，每次先 GET 頁面取得 token 再 POST。
- 學生就讀學年取自成績查詢的 `qYear` 選單；獎懲查詢固定回傳所有學期，缺曠逐學期查詢。
- 課表表頭原始碼為 `<tr'>`，解析前修正；第 13 節（12:10）輸出為「午」。成績前的 `*` 表示不及格，輸出時移除。
- 未登入時 302 轉址回登入頁，回 403。

## v16 臺中科大（ePortal → AIS）

- App 在 ePortal（`eportal.nutc.edu.tw/login.php`）登入，傳 ePortal 的 Cookie。伺服器 POST `redirect2app.php`（`action=get_redirect_url`、`app_id=NUTC_6401`）取得一次性轉導網址，GET 進 AIS（`ais.nutc.edu.tw/student/`）後在同一個 session 查詢；落在 `Login.aspx` 或回傳 `error` 非 0 時回 403。`/ping` 走同樣的流程檢查。
- 只支援日間部（轉導到 `/student/` 以外的系統回 400）。
- 課表取自 `my_week_time.aspx` 的 `var g_ClsTime`，節次時間依開課代碼第一碼（部別）查 AIS 的 classtime 表。
- 期中成績只有本學期（`my_grade.aspx` 的期中成績欄），沒有班平均與排名；歷年成績以 `my_hist_grade.aspx` 的學期選單與 `tr.tr_data[data-yysem]` 組成，第一個有資料的學年視為一年級。
- 缺曠只有本學期，逐節明細在缺曠狀態欄的 `title`。
- 解析邏輯移植自 [NUTC ST HUB](https://nutcsthub.pages.dev)。目前只以合成資料測試，尚未用真實帳號跑過 vocpass 端點，因此 `beta: true`；ePortal 的 `successKeywords` 也待實機確認。

## 驗證

2026-12-07 以各申請者提供的帳號在本機登入，只把 cookie 傳給本機 API，確認 `/ping` 與各端點成功、偽造 cookie 回 403。帳號、密碼、cookie 與原始學生頁面不放入版本控制。亞東的測試帳號沒有獎懲紀錄，該解析器只以合成資料驗證。

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -v
```
