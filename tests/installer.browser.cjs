"use strict";
const assert = require("node:assert/strict");
const { after, before, test } = require("node:test");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
let browser;
before(async () => {
  const executablePath = process.env.OPENV821_CHROME;
  browser = await chromium.launch(executablePath ? {executablePath} : {channel:"chrome"});
});
after(async () => { if (browser) await browser.close(); });

async function fixture(...flags) {
  const args = ["python3","-u","tests/serve_installer_browser.py",...flags];
  const command = process.platform === "win32" ? "wsl.exe" : args.shift();
  if (process.platform === "win32") args.unshift("-d","Ubuntu","--cd",process.cwd(),"--");
  const child = spawn(command,args,{stdio:["pipe","pipe","ignore"]});
  const pending = new Map();
  let nextId = 0;
  const lines = require("node:readline").createInterface({input:child.stdout});
  const metadata = await new Promise((resolve,reject) => {
    const timer = setTimeout(() => {child.kill();reject(new Error("Installer fixture did not start"));},10000);
    lines.on("line", line => {
      if (!line.startsWith("{")) return;
      const parsed = JSON.parse(line);
      if (parsed.origin) { clearTimeout(timer); resolve(parsed); return; }
      const response = pending.get(parsed.id);
      if (!response) return;
      pending.delete(parsed.id);
      response.writeHead(parsed.status, parsed.headers);
      response.end(Buffer.from(parsed.data,"base64"));
    });
    child.once("error", error => {clearTimeout(timer);reject(error);});
    child.once("close", code => {
      clearTimeout(timer);
      pending.forEach(response => { response.writeHead(502); response.end(); });
      pending.clear();
      reject(new Error("Fixture exited " + code));
    });
  });
  // Keep both listeners loopback-only when the browser and fixture run in
  // different OS environments. The fixture itself still authorizes all API calls.
  let origin;
  const transport = require("node:http").createServer(async (request,response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const headers = {...request.headers};
    delete headers.host;
    delete headers.connection;
    if (headers.origin === origin) headers["x-browser-fixture-origin"] = "same";
    const id = ++nextId;
    pending.set(id,response);
    child.stdin.write(JSON.stringify({id,method:request.method,path:request.url,
      headers,data:Buffer.concat(chunks).toString("base64")}) + "\n");
  });
  await new Promise(resolve => transport.listen(0,"127.0.0.1",resolve));
  origin = "http://127.0.0.1:" + transport.address().port;
  return {...metadata, origin, close:() => {transport.close();child.stdin.end();}};
}
async function expectText(page, selector, value) {
  await page.waitForFunction(({selector,value}) => document.querySelector(selector)?.textContent.includes(value),{selector,value});
}
async function shot(page, name) {
  const directory = process.env.OPENV821_SCREENSHOTS;
  if (!directory) return;
  fs.mkdirSync(directory,{recursive:true});
  await page.screenshot({path:path.join(directory,name),fullPage:true});
}

test("actual loopback wizard stages and records health through its authenticated fixture API", async () => {
  const service = await fixture();
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto(service.origin);
    await page.locator("#code").fill("wrong");
    await page.getByRole("button",{name:"Unlock setup"}).click();
    await expectText(page,"#message","Enter the local fixture setup code");
    await page.locator("#code").fill(service.code);
    await page.getByRole("button",{name:"Unlock setup"}).click();
    await expectText(page,"#detected-status","known-unqualified");
    await shot(page,"installer-desktop.png");
    await page.getByRole("button",{name:"Review compatibility"}).click();
    await page.getByRole("button",{name:"Configure network"}).click();
    await page.locator("#ssid").fill("Workshop Fixture");
    await page.locator("#passphrase").fill("fixture-only-passphrase");
    await page.getByRole("button",{name:"Continue to operator access"}).click();
    await page.locator("#public-key").fill(service.public_key);
    await page.getByRole("button",{name:"Save fixture settings"}).click();
    await expectText(page,"#message","Settings saved");
    await page.getByRole("button",{name:"Review fixture bundle"}).click();
    await page.getByRole("button",{name:"Verify and stage bundle"}).click();
    await page.getByRole("button",{name:"Approve",exact:true}).click();
    await page.waitForFunction(() => !document.querySelector("#health").hidden);
    await page.getByRole("button",{name:"Record fixture health pass"}).click();
    await page.getByRole("button",{name:"Approve",exact:true}).click();
    await expectText(page,"#completion-message","An active slot is recorded");
    assert.deepEqual(errors,[]);
  } finally {
    await page.close();
    service.close();
  }
});
test("unsupported installer profile blocks staging on mobile and offers sanitized diagnostics", async () => {
  const service = await fixture("--unsupported");
  const page = await browser.newPage({viewport:{width:390,height:844}});
  try {
    await page.goto(service.origin);
    await page.locator("#code").fill(service.code);
    await page.getByRole("button",{name:"Unlock setup"}).click();
    await expectText(page,"#detected-status","unknown-firmware");
    await page.getByRole("button",{name:"Review compatibility"}).click();
    await expectText(page,"#compatibility-state","Unsupported firmware");
    assert.equal(await page.getByRole("button",{name:"Configure network"}).isDisabled(),true);
    assert.equal(await page.getByRole("button",{name:"Export sanitized status"}).isEnabled(),true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
    await shot(page,"installer-unsupported-mobile.png");
  } finally {
    await page.close();
    service.close();
  }
});

async function showInstallation(page, service) {
  await page.goto(service.origin);
  await page.locator("#code").fill(service.code);
  await page.getByRole("button",{name:"Unlock setup"}).click();
  await expectText(page,"#detected-status","known-unqualified");
  await page.locator('[data-step="installation"]').click();
}
test("real fixture distinguishes cancellation, failed staging, and preserved active slot", async () => {
  const service = await fixture("--stage-failure");
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  const action = page.getByRole("button",{name:"Verify and stage bundle"});
  try {
    await showInstallation(page,service);
    assert.equal(await page.locator('[data-step="welcome"]').getAttribute("data-install-state"),"completed");
    assert.equal(await page.locator('[data-step="modules"]').getAttribute("data-install-state"),"pending");
    await action.click();
    await page.getByRole("button",{name:"Cancel",exact:true}).click();
    await expectText(page,"#message","Cancelled");
    assert.equal(await page.locator("#progress").getAttribute("data-install-state"),"cancelled");
    await action.click();
    await page.getByRole("button",{name:"Approve",exact:true}).click();
    await expectText(page,"#message","Payload digest mismatch");
    await expectText(page,"#message","The previous active slot was preserved");
    assert.equal(await page.locator('[data-step="installation"]').getAttribute("data-install-state"),"failed");
    assert.equal(await page.locator('[data-step="health"]').getAttribute("data-install-state"),"pending");
    assert.equal(await page.locator("#progress").getAttribute("data-install-state"),"failed");
    assert.equal(await page.locator("#progress").getAttribute("value"),"0");
    await shot(page,"installer-stage-failure.png");
  } finally { await page.close(); service.close(); }
});

for (const invalid of [false,true]) {
  test("real fixture reports " + (invalid ? "failed rollback without claiming restoration" : "rollback success only after verifying the slot"), async () => {
    const flags = invalid ? ["--rollback-history","--invalid-rollback"] : ["--rollback-history"];
    const service = await fixture(...flags);
    const page = await browser.newPage({viewport:{width:1366,height:768}});
    let resume;
    try {
      await showInstallation(page,service);
      const request = new Promise(resolve => {
        page.route("**/api/rollback", async route => {
          await new Promise(done => { resume = done; resolve(); });
          await route.continue();
        });
      });
      await page.getByRole("button",{name:"Restore previous runtime"}).click();
      await page.getByRole("button",{name:"Approve",exact:true}).click();
      await request;
      assert.equal(await page.locator('[data-step="installation"]').getAttribute("data-install-state"),"rollback");
      assert.equal(await page.locator("#progress").getAttribute("value"),null);
      await expectText(page,"#message","in progress");
      resume();
      await expectText(page,"#message",invalid ? "Rollback failed" : "Rollback verified");
      assert.equal(await page.locator("#progress").getAttribute("data-install-state"),invalid ? "rollback-failed" : "restored");
      assert.equal(await page.locator("#progress").getAttribute("value"),invalid ? "0" : "1");
      await shot(page,invalid ? "installer-rollback-failed.png" : "installer-rollback-verified.png");
    } finally { resume?.(); await page.close(); service.close(); }
  });
}
