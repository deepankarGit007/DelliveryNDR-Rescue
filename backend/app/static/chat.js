const id = location.pathname.split("/").pop();
const url = `/api/chat/${encodeURIComponent(id)}`;
const list = document.getElementById("messages");
const error = document.getElementById("error");
const form = document.getElementById("composer");
const input = document.getElementById("text");
const button = form.querySelector("button");
const NOTES = {
  opted_out: "You have stopped messages about this order.",
  handoff: "Our support team is looking at this chat.",
  agent: "You are now chatting with our support team.",
};
let sending = false;
let drawn = "";

function bubble(text, sender, at) {
  const item = document.createElement("li");
  item.className = sender;
  if (sender === "agent") {
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = "Support team";
    item.append(who);
  }
  // Links are built as elements, so message text is never read as HTML.
  for (const part of text.split(/(https:\/\/\S+)/)) {
    if (part.startsWith("https://") && sender !== "customer") {
      const link = document.createElement("a");
      link.href = link.textContent = part;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      item.append(link);
    } else {
      item.append(part);
    }
  }
  if (at) {
    const time = document.createElement("time");
    time.dateTime = at;
    time.textContent = new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    item.append(time);
  }
  return item;
}

function draw(chat) {
  const state = JSON.stringify([chat.status, chat.messages.length]);
  if (state === drawn) return;
  drawn = state;
  document.getElementById("order").textContent = [chat.brand, chat.item].filter(Boolean).join(": ");
  list.replaceChildren(...chat.messages.map((m) => bubble(m.text, m.sender, m.at)));
  if (NOTES[chat.status]) list.append(bubble(NOTES[chat.status], "note"));
  list.scrollTop = list.scrollHeight;
  input.disabled = button.disabled = chat.status === "opted_out";
}

async function call(path = "", options) {
  const reply = await fetch(url + path, options);
  const body = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong. Please try again.");
  return body;
}

const explain = (problem) => (problem instanceof TypeError ? "Could not connect. Please try again." : problem.message);

async function refresh() {
  if (sending || document.hidden) return;
  try {
    const chat = await call();
    if (!sending) draw(chat);
    error.textContent = "";
  } catch (problem) {
    error.textContent = explain(problem);
    if (!drawn) document.getElementById("order").textContent = "";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || sending) return;
  sending = true;
  error.textContent = "";
  input.value = "";
  const mine = bubble(text, "customer");
  mine.classList.add("sending");
  const typing = bubble("…", "bot");
  list.append(mine, typing);
  list.scrollTop = list.scrollHeight;
  try {
    const chat = await call("/messages", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    draw(chat);
  } catch (problem) {
    mine.remove();
    typing.remove();
    if (!input.value) input.value = text;
    error.textContent = explain(problem);
  }
  sending = false;
  input.focus();
});

refresh();
setInterval(refresh, 3000);
document.addEventListener("visibilitychange", refresh);
