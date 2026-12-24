import {readFileSync,writeFileSync,existsSync} from "node:fs"
import {resolve} from "node:path"
import {pathToFileURL} from "node:url"
import {chromium} from "@playwright/test"
import assert from "node:assert/strict"
const deps=resolve(process.env.AGENTLEDGER_DOCS_MODULES??"node_modules")
const {marked}=await import(pathToFileURL(resolve(deps,"marked/lib/marked.esm.js")))
const source=readFileSync("README.md","utf8")
const html=marked.parse(source).replace(/<h([1-6])>([^<]+)<\/h\1>/g,(_,n,t)=>'<h'+n+' id="'+t.toLowerCase().replaceAll(" ","-")+'">'+t+'</h'+n+'>')
const anchors=new Set([...html.matchAll(/<h[1-6] id="([^"]+)"/g)].map(m=>m[1]))
for(const match of html.matchAll(/(?:href|src)="([^"]+)"/g)){
  const link=match[1]
  if(link.startsWith("#"))assert.ok(anchors.has(link.slice(1)),link)
  else if(!link.startsWith("http"))assert.ok(existsSync(link),link)
}
const audit=readFileSync("docs/readme-audit.md","utf8")
assert.equal([...audit.matchAll(/^\| \d+ \|/gm)].length,45)
for(const ref of audit.matchAll(/README.md#([\w-]+)/g))assert.ok(anchors.has(ref[1]),ref[1])
const css=readFileSync(resolve(deps,"github-markdown-css/github-markdown-light.css"),"utf8")
writeFileSync(".local/readme.html",'<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><base href="'+pathToFileURL(resolve(".")).href+'/"><style>'+css+'body{max-width:980px;margin:auto;padding:22px}pre{overflow:auto}img{max-width:100%}</style><article class="markdown-body">'+html+'</article></html>')
const browser=await chromium.launch({channel:"chrome"})
const results=[]
for(const width of [1440,390]){
  const page=await browser.newPage({viewport:{width,height:900}})
  await page.goto(pathToFileURL(resolve(".local/readme.html")).href)
  await page.addScriptTag({path:resolve(deps,"mermaid/dist/mermaid.min.js")})
  const stats=await page.evaluate(async()=>{
    const diagrams=document.querySelectorAll("code.language-mermaid")
    window.mermaid.initialize({startOnLoad:false,securityLevel:"strict"})
    for(const [index,code] of [...diagrams].entries()){
      const result=await window.mermaid.render("diagram"+index,code.textContent)
      code.parentElement.outerHTML=result.svg
    }
    await Promise.all([...document.images].map(img=>img.decode()))
    return {diagrams:diagrams.length,images:document.images.length,overflow:document.documentElement.scrollWidth>innerWidth}
  })
  assert.equal(stats.diagrams,7)
  assert.equal(stats.overflow,false)
  results.push({width,...stats})
  await page.screenshot({path:".local/readme-"+width+".png"})
  await page.close()
}
await browser.close()
writeFileSync("evidence/readme.json",JSON.stringify({render:"local Markdown preview",auditItems:45,results},null,2))
console.log(results)
