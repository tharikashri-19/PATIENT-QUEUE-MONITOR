// ── PQMS core.js — CIT Coimbatore ─────────────────────────────────────────

// Live clock
function updateClock() {
  const el = document.getElementById("clock");
  if (!el) return;
  const now = new Date();
  el.textContent = now.toLocaleTimeString("en-IN", { hour12: false });
}
setInterval(updateClock, 1000);
updateClock();

// Auto-dismiss flash messages
document.querySelectorAll(".flash").forEach(function (el) {
  setTimeout(function () {
    el.style.transition = "opacity .4s";
    el.style.opacity = "0";
    setTimeout(function () {
      el.remove();
    }, 400);
  }, 5000);
});

// Live queue badge update (polls /api/queue_state every 4s on queue & dashboard pages)
function liveQueuePoll() {
  fetch("/api/queue_state")
    .then(function (r) {
      return r.json();
    })
    .then(function (d) {
      // Update stat cards if they exist
      var qSize = document.getElementById("stat-waiting");
      var qEmg = document.getElementById("stat-emg");
      var qServ = document.getElementById("stat-served");
      var qTotal = document.getElementById("stat-total");
      if (qSize) qSize.textContent = d.queue_size;
      if (qEmg) qEmg.textContent = d.emg_count;
      if (qServ) qServ.textContent = d.served_count;
      if (qTotal) qTotal.textContent = d.total_today;

      // DOSBox status chip
      var chip = document.getElementById("dosbox-chip");
      if (chip) {
        if (d.dosbox_ok) {
          chip.className = "dosbox-chip ok";
          chip.innerHTML = '<span class="dot dot-ok"></span> DOSBox LIVE';
        } else {
          chip.className = "dosbox-chip err";
          chip.innerHTML = '<span class="dot dot-err"></span> DOSBox OFF';
        }
      }
    })
    .catch(function () {});
}

// Only poll on dashboard and queue pages
if (window.location.pathname === "/" || window.location.pathname === "/queue") {
  setInterval(liveQueuePoll, 4000);
}
