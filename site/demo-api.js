"use strict";
// Static GitHub Pages adapter. Every state change stays inside this document.
window.CameraApi = (() => {
  const validPreset = /^[a-zA-Z0-9_-]{1,32}$/;
  const orientation = /^(normal|horizontal|vertical|rotate180),[01],[01]$/;
  const scenarios = ["online","offline","busy","unsupported","auth","write"];
  const features = {stream:true,imaging:true,ptz:true,presets:true,calibration:true,illumination:true,telemetry:true,orientation:true};
  const presets = new Map([["Doorway",[50,0]],["Workbench",[-50,0]]]);
  let scenario = "online", authenticated = false, position = [0,0], movement, savedOrientation = "normal,0,0";
  const reported = () => "Position: X=" + position[0] + " Y=" + position[1];
  const clamp = (value,min,max) => Math.max(min,Math.min(max,value));
  async function profile() {
    return {name:"Synthetic workshop",version:"Public demonstration",supported:scenario!=="unsupported",fixture:true,
      dimensions:[640,360],features:Object.fromEntries(Object.entries(features).map(([name,value]) => [name,scenario!=="unsupported"&&value]))};
  }
  async function request(path, {body} = {}) {
    if (path !== "/fixture" || !scenarios.includes(body)) throw new Error("Unsupported demonstration request.");
    scenario = body;
    authenticated = false;
  }
  async function authenticate() {
    if (scenario==="offline") throw new Error("Synthetic camera is offline.");
    if (scenario==="auth") throw new Error("Session unavailable in this demonstration state.");
    authenticated = true;
  }
  async function command(endpoint, cmd) {
    if (!authenticated) throw new Error("Session unavailable.");
    if (endpoint==="device" && cmd==="status") return "fixture";
    if (endpoint==="gpio" && ["ir-test","white-test","status"].includes(cmd)) return "Synthetic lighting request completed.";
    if (endpoint!=="ptz") throw new Error("Unsupported demonstration command.");
    if (cmd==="status") return reported();
    if (cmd==="presets") return [...presets.keys()].join("\n");
    if (cmd==="stop") { if (movement) movement.stopped=true; return "Stop requested"; }
    if (cmd==="orientation:get") return savedOrientation;
    if (cmd.startsWith("orientation:set:")) {
      const value=cmd.slice(16);
      if (!orientation.test(value)) throw new Error("Invalid orientation.");
      if (scenario==="write") throw new Error("Simulated write failure.");
      savedOrientation=value;
      return value;
    }
    if (cmd.startsWith("save:") && validPreset.test(cmd.slice(5))) {
      if (scenario==="write") throw new Error("Simulated preset write failure.");
      presets.set(cmd.slice(5), [...position]);
      return "Preset saved: " + cmd.slice(5);
    }
    if (movement) throw new Error("PTZ busy.");
    const [,invertPan,invertTilt]=savedOrientation.split(",");
    const pan=invertPan==="1"?-1:1, tilt=invertTilt==="1"?-1:1;
    const offset={left:[-50*pan,0],right:[50*pan,0],up:[0,50*tilt],down:[0,-50*tilt]};
    const target=offset[cmd] ? [clamp(position[0]+offset[cmd][0],-800,800),clamp(position[1]+offset[cmd][1],-450,150)] :
      ["home","center"].includes(cmd) ? [0,0] : cmd.startsWith("recall:") ? presets.get(cmd.slice(7)) : undefined;
    if (!target) throw new Error("Unsupported demonstration command.");
    const from=[...position];
    movement={stopped:false};
    try {
      for(let step=1;step<=10;step++){
        await new Promise(resolve=>setTimeout(resolve,40));
        if (movement.stopped) return "STOPPED\n"+reported();
        position=from.map((value,index)=>Math.round(value+(target[index]-value)*step/10));
      }
      return "TARGET REACHED\n"+reported();
    } finally { movement=undefined; }
  }
  function snapshot() { return {memory:25487,total:41192,uptime:9279,freeStorage:28917760,address:"192.0.2.42",isp:"Patched",engine:"Loaded",sensor:"Loaded"}; }
  function previewUrl() { return scenario==="busy"?"data:image/gif;base64,AA==":"./workshop.jpg"; }
  return {profile,authenticate,command,snapshot,previewUrl,orientation,presetName:validPreset,request};
})();
