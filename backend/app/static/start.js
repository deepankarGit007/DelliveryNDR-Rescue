const form = document.getElementById("start");
const error = document.getElementById("error");
const button = form.querySelector("button");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  button.disabled = true;
  button.textContent = "Starting…";
  error.textContent = "";
  try {
    const reply = await fetch("/api/demo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    const body = await reply.json();
    if (!reply.ok) throw new Error(body.detail);
    location.href = `/chat/${body.conversation_id}`;
  } catch (problem) {
    error.textContent = problem instanceof TypeError ? "Could not connect. Please try again." : problem.message;
    button.disabled = false;
    button.textContent = "Start chat";
  }
});
// The browser's Back button restores the page as it was, with the button off.
window.addEventListener("pageshow", () => { button.disabled = false; button.textContent = "Start chat"; });
