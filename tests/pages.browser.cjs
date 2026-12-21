"use strict";
const assert = require("node:assert/strict");
const {test,before,after} = require("node:test");
const fs=require("node:fs/promises");
const http=require("node:http");
const path=require("node:path");
const {chromium}=require("playwright");
let server,browser,base;
const root=path.resolve("docs");
const shots=path.resolve("build/pages-screenshots");
const mime={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".svg":"image/svg+xml",".jpg":"image/jpeg"};
before(async()=>{
  await fs.mkdir(shots,{recursive:true});
  server=http.createServer(async(req,res)=>{
    const url=new URL(req.url,"http://local");
    if (!url.pathname.startsWith("/OpenV821/")) {res.writeHead(404).end();return;}
    let route=url.pathname.slice("/OpenV821/".length);
    if (!route||route.endsWith("/")) route+="index.html";
    const out=path.resolve(root,route);
    if(!out.startsWith(root+path.sep)){res.writeHead(404).end();return;}
    try{res.writeHead(200,{"Content-Type":mime[path.extname(out)]});res.end(await fs.readFile(out));}
    catch{res.destroy();}
  });
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  base="http://127.0.0.1:"+server.address().port+"/OpenV821/";
  browser=await chromium.launch({channel:"chrome"});
});
after(async()=>{if(browser)await browser.close();if(server)await new Promise(resolve=>server.close(resolve));});
const heading=(page,title)=>page.getByRole("heading",{level:1,name:title});
const changed=(page,text)=>page.waitForFunction(text=>document.querySelector("#notice").textContent.includes(text),text);
test("project and dashboard assets work anonymously under the project path",async()=>{
  const page=await browser.newPage({viewport:{width:1366,height:768}});
  const requests=[], errors=[];
  page.on("request",r=>requests.push(r.url()));
  page.on("pageerror",e=>errors.push(e.message));
  await page.goto(base);
  await heading(page,"Local control for your camera").waitFor();
  assert.ok(await page.locator(".board img").evaluate(el=>el.complete&&el.naturalWidth>0));
  await page.screenshot({path:path.join(shots,"project-desktop.png"),fullPage:true});
  await page.getByRole("link",{name:"Try the interactive demo"}).click();
  await page.waitForFunction(()=>document.querySelector("#preview").naturalWidth>0);
  await page.getByRole("button",{name:"Pan right"}).click();
  await page.waitForFunction(()=>document.querySelector("#pan").textContent==="50");
  await page.getByRole("button",{name:"Manage presets"}).click();
  await page.locator("#preset-name").fill("Shelf");
  await page.getByRole("button",{name:"Save preset"}).click();
  await page.waitForFunction(()=>document.querySelector("#presets").value==="Shelf");
  await page.screenshot({path:path.join(shots,"dashboard-desktop.png"),fullPage:true});
  assert.deepEqual(errors,[]);
  assert.ok(requests.every(url=>url.startsWith(base)||url.startsWith("data:")));
  assert.ok(requests.every(url=>!url.includes("/cgi-bin/")&&!url.includes("/token.txt")));
  await page.close();
});
test("touch layout, imaging, and theme stay inside the synthetic demo",async()=>{
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  await page.goto(base+"demo/");
  await page.waitForFunction(()=>document.querySelector("#preview").naturalWidth>0);
  await page.getByRole("button",{name:"Open navigation"}).tap();
  await page.screenshot({path:path.join(shots,"dashboard-mobile.png"),fullPage:true});
  await page.getByRole("link",{name:"Imaging",exact:true}).tap();
  await heading(page,"Imaging").waitFor();
  await page.locator("input[name=horizontal]").check();
  await page.getByRole("button",{name:"Save orientation"}).click();
  await changed(page,"Orientation saved");
  await page.getByRole("button",{name:"Open navigation"}).tap();
  await page.getByRole("link",{name:"System",exact:true}).tap();
  await page.locator("#theme").selectOption("light");
  await page.reload();
  assert.equal(await page.locator("html").getAttribute("data-theme"),"light");
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
  await page.close();
});
test("failure, rollback, and offline fixture states have usable text",async()=>{
  const page=await browser.newPage();
  await page.goto(base+"demo/");
  await page.locator("#fixture-scenario").selectOption("offline");
  await page.waitForFunction(()=>document.querySelector("#connection").textContent==="Disconnected");
  await page.getByRole("link",{name:"Component showcase"}).click();
  await page.getByRole("button",{name:"Setup states"}).click();
  await page.locator("#setup-state").selectOption("failed");
  assert.match(await page.locator("#setup-message").textContent(),/Verification failed/);
  await page.screenshot({path:path.join(shots,"installer-failure.png"),fullPage:true});
  await page.locator("#setup-state").selectOption("restored");
  assert.match(await page.locator("#setup-message").textContent(),/Rollback verified/);
  await page.close();
});