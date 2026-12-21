const $ = id => document.getElementById(id);
let code = "";
let csrf = "";

async function api(path, value) {
    const headers = {Authorization: "Bearer " + code};
    const options = {headers, cache: "no-store"};
    if (value !== undefined) {
        Object.assign(headers, {"Content-Type": "application/json", "X-OpenV821-CSRF": csrf});
        Object.assign(options, {method: "POST", body: JSON.stringify(value)});
    }
    const response = await fetch("/api/" + path, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    return data;
}

async function status() {
    const data = await api("status");
    csrf = data.csrf;
    delete data.csrf;
    $("package").replaceChildren(...data.exports.map(name => new Option(name, name)));
    $("packages").hidden = data.exports.length === 0;
    delete data.exports;
    $("status").textContent = JSON.stringify(data, null, 2);
    $("actions").hidden = false;
    $("stage").disabled = !data.compatibility.profile || !!data.state.pending;
    $("healthy").disabled = $("failed").disabled = !data.state.pending;
    $("rollback").disabled = !!data.state.pending || !data.state.previous;
}

async function report(action) {
    try { await action(); }
    catch (error) { $("status").textContent = error.message; }
}

$("unlock").addEventListener("submit", event => {
    event.preventDefault();
    code = $("code").value;
    $("code").value = "";
    $("actions").hidden = true;
    report(status);
});

$("settings").addEventListener("submit", event => {
    event.preventDefault();
    report(async () => {
        await api("settings", {
            ssid: $("ssid").value, passphrase: $("passphrase").value,
            public_key: $("public-key").value
        });
        $("passphrase").value = "";
        $("status").textContent = "Fixture settings saved.";
    });
});

for (const [id, endpoint, fields] of [
    ["stage", "stage", {}], ["healthy", "health", {healthy: true}],
    ["failed", "health", {healthy: false}], ["rollback", "rollback", {}]
]) {
    $(id).addEventListener("click", () => report(async () => {
        if (!confirm($(id).textContent + "?")) return;
        await api(endpoint, {approve: true, ...fields});
        await status();
    }));
}

$("diagnostics").addEventListener("click", () => report(async () => {
    const data = await api("diagnostics");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "openv821-fixture-status.json";
    link.click();
    URL.revokeObjectURL(url);
}));


$("download").addEventListener("click", () => report(async () => {
    const name = $("package").value;
    if (!name || !confirm("Download this diagnostic archive? Levels 2 and 3 may contain private firmware data.")) return;
    const response = await fetch("/api/download", {
        method: "POST", cache: "no-store",
        headers: {Authorization: "Bearer " + code, "Content-Type": "application/json",
                  "X-OpenV821-CSRF": csrf},
        body: JSON.stringify({filename: name, approve: true})
    });
    if (!response.ok) throw new Error((await response.json()).error);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    URL.revokeObjectURL(url);
}));
