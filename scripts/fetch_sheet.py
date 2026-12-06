#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取腾讯文档「小鱼抢跑群」表格里的【阵容码】，生成 data.json。
由 GitHub Actions 每天定时运行；也可本地手动运行。
"""
import json, os, re, sys, time
from playwright.sync_api import sync_playwright

SHEET_URL = os.environ.get("SHEET_URL", "https://docs.qq.com/sheet/DTmVId0dNVmRVTmJC?tab=mdrc0p")
OUT = os.environ.get("OUT", "data.json")

JS_DUMP = r"""() => {
  const app = window.SpreadsheetApp;
  if (!app || !app.workbook) return null;
  const list = app.workbook.worksheetManager.getSheetList();
  const names = list.map(s => (s.sheetProperties && s.sheetProperties.codeName) || "");
  const cells = [];
  list.forEach((s, si) => {
    const g = s.cellDataGrid; if (!g) return;
    const ur = g.usedRange; if (!ur || ur.endRowIndex < 0) return;
    for (let r = 0; r < ur.endRowIndex; r++) {
      for (let c = 0; c <= ur.endColIndex; c++) {
        let t = "";
        try {
          const d = g.getCellData(r, c);
          const v = d && d.value;
          if (v) {
            if (typeof v === "string") t = v;
            else if (v.r) t = v.r.map(x => x.t || "").join("");
            else if (v.t) t = v.t;
          }
        } catch (e) {}
        if (t) cells.push([si, r, c, t]);
      }
    }
  });
  return { names, cells };
}"""


def parse(cells):
    rows = {}
    for si, r, c, t in cells:
        rows.setdefault((si, r), {})[c] = t
    out, seen = [], set()
    for (si, r), row in rows.items():
        for c, text in row.items():
            if "【阵容码】" not in text:
                continue
            for m in re.finditer(r"【阵容码】\s*#{1,2}\s*([^#\n]{1,40}?)\s*#{1,2}\s*([A-Za-z0-9+/=]{20,})", text):
                name = m.group(1).strip()
                code = m.group(2)
                name = re.sub(r"[-—·]\s*(小鱼一图流|一图铲铲|公众号[^-—·]*)\s*$", "", name).strip()
                if code in seen:
                    continue
                seen.add(code)
                note = (row.get(1) or "").replace("\n", " ").strip()
                url = (row.get(6) or "").strip()
                out.append({
                    "n": name or "未命名阵容",
                    "c": code,
                    "t": "" if note == "/" else note[:30],
                    "u": url if url.startswith("http") else "",
                })
    return out


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(SHEET_URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_function(
            "() => !!(window.SpreadsheetApp && window.SpreadsheetApp.workbook)", timeout=90000
        )
        time.sleep(3)
        dump = None
        for _ in range(3):
            dump = page.evaluate(JS_DUMP)
            if dump and dump.get("cells"):
                break
            time.sleep(5)
        browser.close()

    if not dump or not dump.get("cells"):
        print("没有读到表格数据", file=sys.stderr)
        return 1

    codes = parse(dump["cells"])
    print(f"解析到 {len(codes)} 条阵容码")

    old = []
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8")).get("codes", [])
        except Exception:
            old = []
    merged, seen = [], set()
    for x in codes + old:          # 新抓的优先，旧码保留（表格轮换不丢历史）
        if x["c"] in seen:
            continue
        seen.add(x["c"])
        merged.append(x)

    data = {
        "updated": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "source": "小鱼一图流·抢跑群表格",
        "sheet": SHEET_URL,
        "codes": merged,
    }
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"写入 {OUT}：{len(merged)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
