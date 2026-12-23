const $ = (id) => document.getElementById(id);
const REASONS = {
  CUSTOMER_NOT_REACHABLE: "Not reachable", ADDRESS_ISSUE: "Address problem", COD_NOT_READY: "Cash not ready",
  CUSTOMER_REFUSED: "Refused", FUTURE_DELIVERY_REQUESTED: "Asked for later",
};
const BOT_ACTIONS = { reattempt: "book a delivery", address: "change the address", prepaid: "switch to online payment", rto: "return the order" };
const LANGUAGES = { en: "English", hinglish: "Hinglish", hi: "Hindi", ta: "Tamil" };
const OUTCOMES = { reattempt: "Delivery booked", rto: "Returning to seller", address: "Address fixed", prepaid: "Switched to online" };
const TABS = [["handoff,agent", "Needs the desk"], ["waiting", "Waiting"], ["resolved", "Resolved"], ["closed,opted_out", "Closed"], ["", "All"]];
const EVENTS = {
  NDR_RECEIVED: "NDR received", CONTACTED: "Bot messaged the customer", CUSTOMER_REPLIED: "Customer replied",
  BOT_REPLIED: "Bot replied", REMINDER_SENT: "Reminder sent", CLOSED_POLITELY: "Bot ended the chat politely",
  HANDED_TO_DESK: "Passed to the desk", OPTED_OUT: "Customer said STOP", TMS_REATTEMPT: "Delivery booked in the TMS",
  TMS_ADDRESS: "Address updated in the TMS", TMS_PREPAID: "Switched to online payment in the TMS",
  TMS_RTO: "Return confirmed in the TMS", TMS_OPT_OUT: "Opt-out saved in the TMS", TMS_REFUSED: "The TMS refused a change",
  TMS_NOT_CONFIRMED: "The TMS did not confirm a change", DESK_TOOK_OVER: "Desk took over", DESK_HANDED_BACK: "Desk handed back to the bot",
  DESK_REPLIED: "Desk replied", DESK_CLOSED: "Desk closed the chat", DESK_CHANGED_DELIVERY: "Desk changed the delivery",
  DESK_CHANGE_FAILED: "Desk change did not go through",
};
const PLAIN = { reattempt: "delivery slot", address: "address", prepaid: "online payment", rto: "return", opt_out: "opt-out" };

let tab = "handoff,agent";
let offset = 0;
let openId = "";
let chat = null;
let busy = false;
let listCall = 0;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== ""));
  return node;
}

async function call(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const reply = await fetch(`/api/ops/${path}`, options);
  const data = await reply.json().catch(() => ({}));
  if (reply.status === 401 && path !== "login") { showLogin(); throw new Error("Please log in"); }
  if (!reply.ok) {
    const problem = new Error(typeof data.detail === "string" ? data.detail : "Check what you entered and try again");
    problem.needsConfirmation = Boolean(data.detail?.needs_confirmation);
    throw problem;
  }
  return data;
}
const explain = (problem) => (problem instanceof TypeError ? "Could not connect. Trying again." : problem.message);

function showLogin() { $("desk").hidden = true; $("login").hidden = false; }

function ago(time) {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(time)) / 60000));
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes} min`;
  return minutes < 1440 ? `${Math.floor(minutes / 60)} h` : `${Math.floor(minutes / 1440)} d`;
}
const clock = (time) => new Date(time).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function duration(minutes) {
  if (minutes === null) return "none yet";
  if (minutes < 60) return `${Math.round(minutes)} min`;
  return minutes < 1440 ? `${(minutes / 60).toFixed(1)} h` : `${(minutes / 1440).toFixed(1)} days`;
}

function stateText(c) {
  if (c.state === "agent") return c.agent ? `With ${c.agent}` : "With the desk";
  if (c.state === "resolved") return OUTCOMES[c.outcome] || "Resolved";
  return { waiting: "Waiting for customer", handoff: "Needs the desk", closed: "Closed", opted_out: "Said STOP" }[c.state];
}

// --- list and numbers ---

function drawNumbers(m) {
  const items = [
    [m.contacted, "contacted", "Customers who got at least one message. Automated tests are left out."],
    [m.replied, "replied", "Customers who answered at least once."],
    [m.resolved, "resolved", "At least one change was saved in the TMS."],
    [m.rescued_percent === null ? "none yet" : `${m.rescued_percent}%`, `rescued (${m.rescued})`,
      "Share of contacted customers whose parcel is not being returned: new delivery booked, address fixed or paid online. Final delivery is not counted yet."],
    [duration(m.minutes_to_resolve), "to resolve", "Median time from the failed delivery to the first change saved in the TMS."],
    [m.rupees_per_rescue === null ? "none yet" : `₹${m.rupees_per_rescue}`, "AI cost per rescue",
      `AI cost only: ₹${m.ai_rupees} so far. WhatsApp fees would come on top.`],
  ];
  $("numbers").replaceChildren(...items.map(([value, name, help]) =>
    el("div", { title: help }, el("dt", {}, name), el("dd", {}, String(value)))));
}

function drawTabs(counts) {
  const all = Object.values(counts).reduce((a, b) => a + b, 0);
  $("tabs").replaceChildren(...TABS.map(([value, name]) => {
    const count = value ? value.split(",").reduce((sum, key) => sum + (counts[key] || 0), 0) : all;
    const button = el("button", { type: "button" }, `${name} `, el("b", {}, String(count)));
    button.setAttribute("aria-pressed", String(tab === value));
    button.addEventListener("click", () => { tab = value; offset = 0; loadList(); });
    return button;
  }));
}

function drawRows(data) {
  const speaker = { customer: "", bot: "Bot: ", agent: "Desk: " };
  const focused = document.activeElement?.dataset?.id;
  const top = $("rows").scrollTop;
  $("rows").replaceChildren(...data.rows.map((r) => {
    const button = el("button", { type: "button" },
      el("span", { className: "name" }, r.customer), el("span", { className: "when" }, ago(r.updated_at)),
      el("span", {}, `${r.brand}, ${REASONS[r.reason] || r.reason}`), el("span", { className: `state ${r.state} ${r.outcome}` }, stateText(r)),
      el("span", { className: "last" }, (speaker[r.last_sender] || "") + r.last_text));
    button.dataset.id = r.id;
    if (r.id === openId) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => openChat(r.id));
    return el("li", {}, button);
  }));
  if (!data.rows.length) $("rows").append(el("li", { className: "none" }, tab === "handoff,agent" && ![...new FormData($("filters")).values()].some(Boolean) ? "Nothing needs the desk right now." : "No chats match these filters."));
  $("rows").scrollTop = top;
  if (focused) $("rows").querySelector(`[data-id="${focused}"]`)?.focus({ preventScroll: true });
  $("range").textContent = data.total ? `${offset + 1} to ${offset + data.rows.length} of ${data.total}` : "";
  $("previous").disabled = offset === 0;
  $("next").disabled = offset + data.rows.length >= data.total;
}

async function loadList() {
  const mine = ++listCall;
  const query = new URLSearchParams(new FormData($("filters")));
  query.set("state", tab);
  query.set("offset", offset);
  const data = await call(`conversations?${query}`);
  if (mine !== listCall) return; // a newer request is on its way
  $("login").hidden = true;
  $("desk").hidden = false;
  drawNumbers(data.metrics);
  drawTabs(data.counts);
  const brand = $("filters").brand;
  if (brand.options.length !== data.brands.length + 1) {
    const chosen = brand.value;
    brand.replaceChildren(el("option", { value: "" }, "All brands"), ...data.brands.map((b) => el("option", { value: b }, b)));
    brand.value = chosen;
  }
  drawRows(data);
}

// --- one chat ---

async function openChat(id) {
  openId = id;
  chat = null;
  const data = await call(`conversations/${id}`).catch((problem) => { $("offline").textContent = explain(problem); });
  if (!data || openId !== id) return;
  $("desk").classList.add("reading");
  $("desk").classList.remove("show-parcel");
  drawChat(data, true);
  loadList().catch(() => {});
}

function messageItem(m) {
  const who = { customer: "Customer", bot: "Bot", agent: "Desk" }[m.sender];
  const time = el("time", { dateTime: m.at }, clock(m.at));
  return el("li", { className: m.sender }, el("span", { className: "who" }, who), m.text, time);
}

async function act(work) {
  if (busy) return false;
  busy = true;
  document.querySelectorAll("#talk button, #parcel button").forEach((b) => { b.disabled = true; });
  let problem = null;
  try { drawChat(await work(), true); } catch (caught) { problem = caught; }
  busy = false;
  if (problem) {
    // Read the chat again: a failed change can still have added to the timeline.
    const fresh = await call(`conversations/${openId}`).catch(() => null);
    if (fresh) drawChat(fresh, true);
    if (problem.needsConfirmation) warnAboutMoney(); else $("talk-error").textContent = explain(problem);
  }
  loadList().catch(() => {});
  return !problem;
}

let draftText = "";

function drawChat(data, force) {
  const same = chat && chat.id === data.id && JSON.stringify(chat) === JSON.stringify(data);
  if (same && !force) return;
  const typing = $("reply")?.value ?? "";
  const hadFocus = document.activeElement?.id === "reply";
  if (chat && chat.id === data.id && typing) draftText = typing;
  if (!chat || chat.id !== data.id) draftText = "";
  chat = data;
  const verb = (name) => act(() => call(`conversations/${data.id}/${name}`, {}));
  const button = (text, className, onclick) => {
    const b = el("button", { type: "button", className }, text);
    b.addEventListener("click", onclick);
    return b;
  };
  const readOnly = data.source === "eval";
  const buttons = el("div", { className: "buttons" },
    button("Shipment", "outline toggle-parcel", () => $("desk").classList.toggle("show-parcel")));
  if (data.mine) buttons.append(button("Hand back to bot", "outline", () => verb("handback")), button("Close chat", "outline", () => verb("close")));
  else if (!data.agent && !readOnly && data.state !== "opted_out") buttons.append(button("Take over", "", () => verb("takeover")));

  const list = el("ol", { className: "messages" }, ...data.messages.map(messageItem));
  const foot = el("div", { className: "foot" }, el("p", { className: "error", id: "talk-error", role: "alert" }));
  if (data.mine) {
    const input = el("input", { id: "reply", maxLength: 1000, autocomplete: "off", value: draftText, placeholder: `Reply in ${LANGUAGES[data.language]}` });
    input.setAttribute("aria-label", "Reply to the customer");
    const form = el("form", {}, input, el("button", {}, "Send"));
    form.addEventListener("submit", (event) => { event.preventDefault(); sendReply(false); });
    foot.append(form);
  } else {
    foot.append(el("p", {}, readOnly ? "This is an automated test. It is read-only."
      : data.state === "opted_out" ? "The customer said STOP. Nobody can message them."
      : data.agent ? `${data.agent} is handling this chat.` : data.state === "handoff" ? "This chat is waiting for a person. Take over to reply."
      : ["resolved", "closed"].includes(data.state) ? "This chat is finished. The bot answers if the customer writes again."
      : "The bot is handling this chat. Take over to reply yourself."));
  }
  $("talk").replaceChildren(
    el("div", { className: "head" },
      button("Back", "quiet back", () => { $("desk").classList.remove("reading"); openId = ""; }),
      el("h2", {}, data.customer.name), el("span", { className: `state ${data.state} ${data.outcome}` }, stateText(data)), buttons),
    list, foot);
  list.scrollTop = list.scrollHeight;
  if (hadFocus) $("reply")?.focus();
  drawParcel(data);
}

async function sendReply(confirmed) {
  const text = $("reply").value.trim();
  if (!text) return;
  draftText = text;
  const id = openId;
  const sent = await act(async () => {
    const data = await call(`messages/${id}`, { text, confirmed });
    $("reply").value = "";
    draftText = "";
    return data;
  });
  if (sent) $("reply")?.focus();
}

function warnAboutMoney() {
  const box = el("div", { className: "warning", role: "alert" },
    "This mentions a discount, refund or free service. Dellivery cannot promise any of these.");
  const send = el("button", { type: "button", className: "outline" }, "It is not a promise, send it");
  send.addEventListener("click", () => sendReply(true));
  box.append(send);
  document.querySelector("#talk .foot").prepend(box);
}

function drawParcel(d) {
  const open = [...document.querySelectorAll("#parcel details[open]")].map((x) => x.dataset.name);
  const kept = {};
  document.querySelectorAll("#parcel form [name]").forEach((x) => { kept[x.name] = x.value; });
  const sameChat = $("parcel").dataset.id === d.id;
  const a = d.address;
  const parts = [
    el("h3", {}, d.awb),
    el("p", {}, `${d.brand}: ${d.items.join(", ")}`),
    el("p", {}, `₹${d.cod_amount} ${d.link_sent ? "to pay online, link sent" : "cash on delivery"}`),
    el("p", {}, `Attempt ${d.attempt_no} failed ${clock(d.attempted_at)}`),
    el("p", {}, `Reason: ${REASONS[d.reason] || d.reason}`),
    d.remark ? el("p", { className: "muted" }, `Courier's note: ${d.remark}`) : "",
    el("h3", {}, "Customer"),
    el("p", {}, `${d.customer.name}, ${LANGUAGES[d.language]}`),
    el("p", {}, d.customer.phone),
    el("p", {}, [a.line1, a.landmark, a.city, a.pincode].filter(Boolean).join(", ")),
    el("p", { className: "muted" }, "Address on file when the delivery failed"),
  ];
  if (d.source !== "eval") {
    parts.push(el("p", {}, el("a", { href: `/chat/${d.id}`, target: "_blank", rel: "noopener" }, "Open the customer's chat page")));
  }
  const toDesk = Object.keys(BOT_ACTIONS).filter((a) => !d.rules.actions.includes(a));
  parts.push(el("h3", {}, "Brand rules"),
    el("p", {}, `${d.rules.tone[0].toUpperCase()}${d.rules.tone.slice(1)} tone, in ${d.rules.languages.map((l) => LANGUAGES[l]).join(", ")}`),
    el("p", { className: "muted" }, toDesk.length ? `Only the desk may: ${toDesk.map((a) => BOT_ACTIONS[a]).join(", ")}` : "The bot may do everything itself"));
  if (d.mine) parts.push(el("h3", {}, "Change the delivery"), ...changeForms(d));
  parts.push(el("h3", {}, "Timeline"), el("ol", { className: "route" }, ...d.timeline.map(stop)));
  const close = el("button", { type: "button", className: "outline toggle-parcel" }, "Close shipment");
  close.addEventListener("click", () => $("desk").classList.remove("show-parcel"));
  parts.unshift(close);
  const top = $("parcel").scrollTop;
  $("parcel").replaceChildren(...parts.filter(Boolean));
  $("parcel").hidden = false;
  if (sameChat) {
    open.forEach((name) => { const x = document.querySelector(`#parcel details[data-name="${name}"]`); if (x) x.open = true; });
    document.querySelectorAll("#parcel form [name]").forEach((x) => { if (kept[x.name]) x.value = kept[x.name]; });
    $("parcel").scrollTop = top;
  } else { $("parcel").scrollTop = 0; }
  $("parcel").dataset.id = d.id;
}

function stop(event) {
  const kind = event.event;
  const bad = ["TMS_REFUSED", "TMS_NOT_CONFIRMED", "OPTED_OUT", "HANDED_TO_DESK", "DESK_CHANGE_FAILED"].includes(kind);
  const detail = kind === "NDR_RECEIVED" ? REASONS[event.detail] || event.detail : PLAIN[event.detail] || event.detail;
  return el("li", { className: bad ? "bad" : kind.startsWith("TMS_") ? "tms" : kind.startsWith("DESK_") ? "desk-event" : "" },
    EVENTS[kind] || kind, el("span", {}, detail ? `${clock(event.at)}, ${detail}` : clock(event.at)));
}

function changeForms(d) {
  const field = (name, label, props = {}) => el("label", {}, label, el("input", { name, ...props }));
  const make = (name, title, fields, submit, danger, read) => {
    const form = el("form", {}, ...fields, el("button", { className: danger ? "danger" : "" }, submit));
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      act(() => call(`changes/${d.id}`, { action: name, ...read(form) }));
    });
    const box = el("details", {}, el("summary", {}, title), form);
    box.dataset.name = name;
    return box;
  };
  const days = el("select", { name: "day" }, ...d.days.map((x) => el("option", { value: x.day }, x.label)));
  const slots = el("select", { name: "slot" });
  const fill = () => slots.replaceChildren(...(d.days.find((x) => x.day === days.value)?.slots || []).map((s) => el("option", { value: s }, s)));
  days.addEventListener("change", fill);
  fill();
  return [
    make("reattempt", "Book a delivery", [el("label", {}, "Day", days), el("label", {}, "Time", slots)], "Book delivery", false,
      () => ({ day: days.value, slot: slots.value })),
    make("address", "Correct the address", [
      field("line1", "House number and street", { required: true, minLength: 3, maxLength: 200 }),
      field("landmark", "Landmark", { maxLength: 100 }),
      field("pincode", "Pincode", { required: true, pattern: "[1-9][0-9]{5}", title: "6 digits", inputMode: "numeric" }),
    ], "Save address", false, (f) => ({ line1: f.line1.value.trim(), landmark: f.landmark.value.trim(), pincode: f.pincode.value })),
    d.outcome === "rto" ? "" : make("prepaid", d.link_sent ? "Send the payment link again" : "Send a payment link", [
      el("p", { className: "muted" }, d.link_sent ? `The customer gets the same link for ₹${d.cod_amount}.`
        : `The order changes from cash to online payment, and the customer gets a link for ₹${d.cod_amount} in this chat.`),
    ], "Send link", false, () => ({})),
    make("rto", "Return to the seller", [el("p", { className: "muted" }, "The customer is told. The brand pays for the return.")], "Return parcel", true, () => ({})),
  ];
}

// --- wiring ---

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  $("login-error").textContent = "";
  try {
    await call("login", { username: form.username.value, password: form.password.value });
    form.password.value = "";
    await loadList();
  } catch (problem) { $("login-error").textContent = explain(problem); }
});
$("logout").addEventListener("click", async () => { await call("logout", {}).catch(() => {}); location.reload(); });
$("filters").addEventListener("submit", (event) => event.preventDefault());
$("filters").addEventListener("change", () => { offset = 0; loadList().catch(() => {}); });
let typingTimer;
$("filters").q.addEventListener("input", () => {
  clearTimeout(typingTimer);
  typingTimer = setTimeout(() => { offset = 0; loadList().catch(() => {}); }, 300);
});
$("previous").addEventListener("click", () => { offset = Math.max(0, offset - 50); loadList().catch(() => {}); });
$("next").addEventListener("click", () => { offset += 50; loadList().catch(() => {}); });

async function refresh() {
  if (document.hidden || busy || $("desk").hidden) return;
  try {
    await loadList();
    if (openId && !busy) {
      const id = openId;
      const data = await call(`conversations/${id}`);
      if (id === openId && !busy) drawChat(data, false);
    }
    $("offline").textContent = "";
  } catch (problem) { $("offline").textContent = explain(problem); }
}
setInterval(refresh, 4000);
document.addEventListener("visibilitychange", refresh);
loadList().catch((problem) => { if (!$("login").hidden) return; showLogin(); $("login-error").textContent = explain(problem); });
