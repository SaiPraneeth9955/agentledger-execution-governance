import {test} from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
const data=JSON.parse(readFileSync("dist/evidence.json","utf8"))
test("public evidence is complete and excludes raw prompts and customer identifiers",()=>{
  assert.equal(data.runs.length,97)
  assert.equal(new Set(data.runs.map(r=>r.run.id)).size,97)
  for(const r of data.runs){
    assert.equal(r.verified,true)
    assert.equal(r.events.length,r.anchor.seq)
    assert.equal(r.events.at(-1).digest,r.anchor.digest)
    assert.ok(!("text" in r.run)&&!("customer" in r.run)&&!("context" in r.run))
    assert.equal(r.run.origin,null)
  }
})
test("failed cases and both arms survive static export",()=>{
  for(const mode of ["single","multi"]){
    const rows=data.runs.filter(r=>r.run.mode===mode&&!r.fixture)
    assert.equal(rows.length,48)
    assert.equal(rows.filter(r=>r.success).length,42)
    assert.equal(rows.filter(r=>r.run.approval).length,6)
  }
})
