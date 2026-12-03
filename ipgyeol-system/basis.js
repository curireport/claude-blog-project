// 입결자료집 웹(docs/ipgyeol/index.html)의 판정 전처리 코드를 그대로 꺼내 실행한다.
// - 컷 종류 판별(basisOf: 비고를 읽어 50%컷·평균·최저 등 구분)
// - 이상값 표시(flagRows)
// 입력: stdin으로 [{univ,dept,track,kind,name,field,note,g50,g70,p50,p70}] JSON
// 출력: stdout으로 [[b50,b70,flag], ...] JSON (입력 순서 그대로)
const fs = require("fs");
const path = require("path");
const page = fs.readFileSync(path.join(__dirname, "..", "docs", "ipgyeol", "index.html"), "utf8");

function block(startPat, endPat) {
  const a = page.indexOf(startPat);
  const b = page.indexOf(endPat, a);
  if (a < 0 || b < 0) throw new Error("코드를 찾지 못함: " + startPat);
  return page.slice(a, b);
}
function fn(name) {
  const a = page.indexOf("function " + name + "(");
  if (a < 0) throw new Error("함수를 찾지 못함: " + name);
  let i = page.indexOf("{", a), d = 0;
  for (; i < page.length; i++) {
    if (page[i] === "{") d++;
    else if (page[i] === "}" && --d === 0) return page.slice(a, i + 1);
  }
}
function line(startPat) {
  const a = page.indexOf(startPat);
  return page.slice(a, page.indexOf("\n", a));
}

const code = [
  line("const num="), line("const fmt="),
  block("const QUAL=", "function qualOf"), fn("qualOf"),
  block("// == BASIS START ==", "// == BASIS END =="),
  line("const LOWB="), line("const MEDRE="),
  fn("lineOf"), fn("kgOf"), fn("flagRows"),
  "return {basisOf, flagRows, qualOf};",
].join("\n");
const { basisOf, flagRows, qualOf } = new Function(code)();

const rows = JSON.parse(fs.readFileSync(0, "utf8"));
for (const r of rows) {
  const s = r.track === "수시";
  r.b50 = (s ? r.g50 : r.p50) == null ? "" : basisOf(r.note, "50") || "50%컷";
  r.b70 = (s ? r.g70 : r.p70) == null ? "" : basisOf(r.note, "70") || "70%컷";
  // 1.0.15 normalize와 같게: 전형명으로 못 찾으면 학과명의 '(지역인재)'로 판별
  r.qual = qualOf(r.name) || (/\(지역인재\)/.test(r.dept || "") ? "지역인재" : "");
}
flagRows(rows);
process.stdout.write(JSON.stringify(rows.map(r => [r.b50, r.b70, r.flag || ""])));
