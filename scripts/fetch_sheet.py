#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取腾讯文档「小鱼抢跑群」表格：阵容名 / 强度 / 简介 / 阵容码，生成 data.json。"""
import json, os, re, sys, time
from playwright.sync_api import sync_playwright

SHEET_URL = os.environ.get("SHEET_URL", "https://docs.qq.com/sheet/DTmVId0dNVmRVTmJC?tab=mdrc0p")
OUT = os.environ.get("OUT", "data.json")

JS_DUMP = r"""() => {
  const app = window.SpreadsheetApp;
  if (!app || !app.workbook) return null;
  const s = app.workbook.worksheetManager.getSheetList()[0];
  const g = s && s.cellDataGrid; if (!g) return null;
  const ur = g.usedRange; if (!ur || ur.endRowIndex < 0) return null;
  const rows = [];
  for (let r = 0; r < ur.endRowIndex; r++) {
    const row = [];
    for (let c = 0; c <= 9; c++) {
      let t = "";
      try {
        const d = g.getCellData(r, c), v = d && d.value;
        if (v) {
          if (typeof v === "string") t = v;
          else if (v.r) t = v.r.map(x => x.t || "").join("");
          else if (v.t) t = v.t;
        }
      } catch (e) {}
      row.push(String(t).replace(/\n/g, " ").trim());
    }
    rows.push(row);
  }
  return rows;
}"""

TIER_ORDER = {"SS": 0, "S+": 1, "S": 2, "S-": 3, "A+": 4, "A": 5, "A-": 6,
              "B+": 7, "B": 8, "B-": 9, "C": 10, "D": 11}
CODE_RE = re.compile(r"【阵容码】\s*#{1,2}\s*([^#\n]{1,40}?)\s*#{1,2}\s*([A-Za-z0-9+/=]{20,})")


def norm_tier(x):
    x = (x or "").strip().upper().replace("＋", "+").replace("－", "-")
    return x if x in TIER_ORDER else None


def parse(rows):
    out, seen, cur = [], set(), None
    for row in rows:
        row = (row + [""] * 10)[:10]
        tier = norm_tier(row[0])
        if tier and "阵容码" in row[5]:
            cur = tier
            continue
        m = CODE_RE.search(row[5])
        if not m:
            continue
        code = m.group(2)
        if code in seen:
            continue
        seen.add(code)
        name = re.sub(r"[-—·]\s*(小鱼一图流|一图铲铲|公众号[^-—·]*)\s*$", "", m.group(1).strip()).strip()
        intro = []
        for i in (1, 2, 7):
            v = row[i]
            if v and v != "/" and v not in intro:
                intro.append(v)
        core = row[3] if row[3] not in ("", "/") else ""
        url = row[6] if row[6].startswith("http") else ""
        out.append({"n": name, "c": code, "t": "；".join(intro)[:90],
                    "tier": cur or "?", "u": url, "core": core})
    out.sort(key=lambda x: (TIER_ORDER.get(x["tier"], 99), x["n"]))
    return out


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(SHEET_URL, wait_until="domcontentloaded", timeout=90000)
        page.wait_for_function("() => !!(window.SpreadsheetApp && window.SpreadsheetApp.workbook)", timeout=90000)
        time.sleep(3)
        rows = None
        for _ in range(3):
            rows = page.evaluate(JS_DUMP)
            if rows:
                break
            time.sleep(5)
        browser.close()

    if not rows:
        print("没有读到表格数据", file=sys.stderr)
        return 1

    codes = parse(rows)
    print(f"解析到 {len(codes)} 条阵容码")

    old = []
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8")).get("codes", [])
        except Exception:
            old = []
    # 新抓的优先；旧码保留（表格轮换不丢历史）
    merged, seen = [], set()
    for x in codes + old:
        if x["c"] in seen:
            continue
        seen.add(x["c"])
        merged.append(x)
    merged.sort(key=lambda x: (TIER_ORDER.get(x.get("tier", "?"), 99), x.get("n", "")))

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
