import os
import time
import hashlib
import threading
from datetime import datetime, date, timedelta
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = "PQMS_CIT_2024_MSc"

BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
SHARED_DIR = os.path.join(BASE_DIR, "emu", "shared")
CMD_PATH   = os.path.join(SHARED_DIR, "CMD.TXT")
RES_PATH   = os.path.join(SHARED_DIR, "RESULT.TXT")

os.makedirs(SHARED_DIR, exist_ok=True)

patient_registry = []  
served_history   = []  

DOCTORS = [
    {"name": "Dr. Priya Ramesh",   "dept": "General Medicine", "status": "Available", "slots": 12,
     "current_patient": None, "free_at": None, "service_mins": 0},
    {"name": "Dr. Karthik Iyer",   "dept": "Cardiology",       "status": "Available", "slots": 8,
     "current_patient": None, "free_at": None, "service_mins": 0},
    {"name": "Dr. Meena Sundaram", "dept": "Orthopaedics",     "status": "Available", "slots": 10,
     "current_patient": None, "free_at": None, "service_mins": 0},
    {"name": "Dr. Rajan Pillai",   "dept": "Neurology",        "status": "Available",  "slots": 0,
     "current_patient": None, "free_at": None, "service_mins": 0},
]

appointments = []


def _write_cmd(op_hex: str, arg1=0, arg2=0, arg3=0, arg4=0) -> None:
    cmd = f"{op_hex} {arg1} {arg2} {arg3} {arg4}\r\n"
    with open(CMD_PATH, "w") as f:
        f.write(cmd)
    print(f"--> [DEBUG] Wrote to CMD.TXT: {cmd.strip()}")


def _read_result(timeout=5.0) -> dict:

    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(RES_PATH):
            try:
                with open(RES_PATH, "r") as f:
                    lines = f.readlines()
                result = {}
                for line in lines:
                    line = line.strip()
                    if "=" in line:
                        k, v = line.split("=", 1)
                        result[k.strip()] = v.strip()
                print(f"<-- [DEBUG] Read from RESULT.TXT: {result}")
                return result
            except Exception:
                pass
        time.sleep(0.1)
    return {"STATUS": "DOSBOX_TIMEOUT", "QUEUE_SIZE": "0", "EMG_COUNT": "0",
            "NORMAL_COUNT": "0", "SERVED_COUNT": "0"}


def _asm_call(op_hex: str, arg1=0, arg2=0, arg3=0, arg4=0) -> dict:
    # Remove 
    if os.path.exists(RES_PATH):
        try:
            os.remove(RES_PATH)
        except Exception:
            pass
    _write_cmd(op_hex, arg1, arg2, arg3, arg4)
    return _read_result()


def _get_queue_state() -> dict:

    # Remove 
    for path in (RES_PATH, CMD_PATH):
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass
    _write_cmd("03")
    result = _read_result(timeout=2.0)
    if result.get("STATUS") == "DOSBOX_TIMEOUT":
        try:
            os.remove(CMD_PATH)
        except Exception:
            pass
    return result


def _pat_id_hash(name: str, dob: str) -> int:
    raw = hashlib.md5(f"{name}{dob}".encode()).digest()
    return (raw[0] << 8 | raw[1]) & 0xFFFF


def _arrival_minutes() -> int:
    """Current time as minutes from midnight (fits in a WORD)."""
    now = datetime.now()
    return now.hour * 60 + now.minute

WAIT_NORMAL_MINS     = 0    # queue wait before normal patient is auto-assigned
WAIT_EMERGENCY_MINS  = 0    # queue wait before emergency patient is auto-assigned
SERVE_NORMAL_MINS    = 10   # service duration for a normal patient
SERVE_EMERGENCY_MINS = 5    # service duration for an emergency patient

_sched_lock = threading.Lock()


def _assign_to_doctor(doc: dict, pat: dict, now: datetime) -> None:
    service_mins = SERVE_EMERGENCY_MINS if pat["priority"] == "Emergency" else SERVE_NORMAL_MINS
    doc["current_patient"] = pat
    doc["status"]          = "Busy"
    doc["free_at"]         = now + timedelta(minutes=service_mins)
    doc["service_mins"]    = service_mins
    pat["assigned_doctor"]  = doc["name"]
    pat["assign_time"]      = now.strftime("%H:%M")
    pat["service_ends_at"]  = doc["free_at"].strftime("%H:%M")
    pat["in_service"]       = True


def _auto_scheduler_tick() -> None:

    now = datetime.now()

    for doc in DOCTORS:
        if doc["status"] == "Busy" and doc["free_at"] and now >= doc["free_at"]:
            pat = doc.get("current_patient")
            if pat:
                served_ids = {s["id"] for s in served_history}
                if pat["id"] not in served_ids:
                    res = _asm_call("02")         
                    if res.get("STATUS") == "DOSBOX_TIMEOUT":
                        continue 
                        
                    pat["served_time"] = now.strftime("%H:%M")
                    pat["auto_served"] = True
                    pat["in_service"]  = False
                    served_history.append(pat)
            doc["current_patient"] = None
            doc["free_at"]         = None
            doc["service_mins"]    = 0
            doc["status"]          = "Available"

    assigned_ids = {d["current_patient"]["id"]
                    for d in DOCTORS if d.get("current_patient")}
    served_ids   = {s["id"] for s in served_history}

    waiting = [
        p for p in patient_registry
        if p["id"] not in served_ids and p["id"] not in assigned_ids
    ]
    waiting.sort(key=lambda p: (0 if p["priority"] == "Emergency" else 1,
                                p.get("arrival", 0)))

    for pat in waiting:
        try:
            reg_dt = datetime.strptime(
                f"{pat['reg_date']} {pat['reg_time']}", "%Y-%m-%d %H:%M"
            )
        except ValueError:
            continue

        wait_mins = (now - reg_dt).total_seconds() / 60.0
        threshold = (WAIT_EMERGENCY_MINS if pat["priority"] == "Emergency"
                     else WAIT_NORMAL_MINS)
        if wait_mins < threshold:
            continue   

        available  = [d for d in DOCTORS if d["status"] == "Available"]
        doc_match = [d for d in available if d["name"] == pat.get("pref_doc")]
        chosen = doc_match[0] if doc_match else (available[0] if available else None)

        if chosen:
            _assign_to_doctor(chosen, pat, now)
            continue

        if pat["priority"] == "Emergency":

            victims = [
                d for d in DOCTORS
                if d["status"] == "Busy"
                and d.get("current_patient")
                and d["current_patient"]["priority"] == "Normal"
            ]
            if victims:
                victims.sort(key=lambda d: d["free_at"] or datetime.max)
                victim_doc = victims[0]
                preempted  = victim_doc["current_patient"]

                preempted["reg_time"]  = now.strftime("%H:%M")
                preempted["preempted"] = True
                preempted["in_service"] = False
                preempted.pop("assigned_doctor",  None)
                preempted.pop("assign_time",       None)
                preempted.pop("service_ends_at",   None)

                # Free the doctor
                victim_doc["current_patient"] = None
                victim_doc["free_at"]         = None
                victim_doc["service_mins"]    = 0
                victim_doc["status"]          = "Available"

                _assign_to_doctor(victim_doc, pat, now)


def _scheduler_loop() -> None:
    while True:
        try:
            with _sched_lock:
                _auto_scheduler_tick()
        except Exception:
            pass
        time.sleep(10)

_sched_thread = threading.Thread(target=_scheduler_loop, daemon=True)
_sched_thread.start()


@app.route("/")
def index():
    state = _get_queue_state()
    today_reg = [p for p in patient_registry if p["reg_date"] == str(date.today())]
    actual_waiting = [p for p in patient_registry if not p.get("served_time") and not p.get("in_service")]
    actual_emg = sum(1 for p in actual_waiting if p["priority"] == "Emergency")
    ctx = {
        "total_today":   len(today_reg),
        "waiting_now":   len(actual_waiting),
        "emergencies":   actual_emg,
        "served_today":  len(served_history),
        "queue_state":   state,
        "doctors":       DOCTORS,
        "recent_queue":  actual_waiting[-5:][::-1],
        "dosbox_ok":     state.get("STATUS") != "DOSBOX_TIMEOUT",
    }
    return render_template("index.html", **ctx)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name     = request.form.get("name", "").strip()
        dob      = request.form.get("dob", "").strip()
        gender   = request.form.get("gender", "M")
        phone    = request.form.get("phone", "").strip()
        priority = int(request.form.get("priority", 2))   
        symptoms = request.form.get("symptoms", "").strip()
        pref_doc = request.form.get("pref_doc", "Any Available")

        if not name or not dob:
            flash("Name and Date of Birth are required.", "error")
            return redirect(url_for("register"))

        pat_hash   = _pat_id_hash(name, dob)
        arrival    = _arrival_minutes()
        result     = _asm_call("01", pat_hash, priority, arrival, 0)
        status     = result.get("STATUS", "ERROR")
        
        if status == "DOSBOX_TIMEOUT":
            flash("Error: DOSBox emulator is not running! Cannot register patient.", "error")
            return redirect(url_for("register"))
            
        queue_size = int(result.get("QUEUE_SIZE", 0))
        mem_addr   = result.get("MEM_ADDR", "????")

        patient = {
            "id":        len(patient_registry) + 1,
            "name":      name,
            "dob":       dob,
            "gender":    gender,
            "phone":     phone,
            "priority":  "Emergency" if priority == 1 else "Normal",
            "symptoms":  symptoms,
            "pref_doc":  pref_doc,
            "reg_date":  str(date.today()),
            "reg_time":  datetime.now().strftime("%H:%M"),
            "arrival":   arrival,
            "hash":      pat_hash,
            "asm_status": status,
            "mem_addr":   mem_addr,
            "queue_pos":  queue_size,
        }
        patient_registry.append(patient)

        with _sched_lock:
            try:
                _auto_scheduler_tick()
            except Exception:
                pass

        if patient.get("in_service") and patient.get("assigned_doctor"):
            flash(f"Patient {patient['name']} registered and immediately assigned to {patient['assigned_doctor']}.", "success")
        else:
            flash(f"Patient {patient['name']} registered! Added to Wait Queue successfully.", "success")
            
        return redirect(url_for("queue_view"))

    waiting = [p for p in patient_registry if not p.get('served_time') and not p.get('in_service')]
    active_docs = [d for d in DOCTORS if d["status"] != "On Leave"]
    
    time_for_waiting = sum(10 if p["priority"] == "Normal" else 5 for p in waiting)
    
    now = datetime.now()
    remaining_times = []
    for d in active_docs:
        if d.get("current_patient") and d.get("free_at"):
            rem = (d["free_at"] - now).total_seconds() / 60.0
            remaining_times.append(max(0, rem))
        else:
            remaining_times.append(0)
            
    doc_count = len(active_docs)
    if doc_count > 0:
        safe_rem = min(remaining_times) if remaining_times else 0
        estimated_wait = int(safe_rem + (time_for_waiting / doc_count))
    else:
        estimated_wait = int(time_for_waiting)
    
    return render_template("register.html", doctors=DOCTORS, estimated_wait=estimated_wait)


@app.route("/queue")
def queue_view():
    state = _get_queue_state()
    actual_waiting = [p for p in patient_registry if not p.get("served_time") and not p.get("in_service")]
    actual_emg = [p for p in actual_waiting if p["priority"] == "Emergency"]
    actual_norm = [p for p in actual_waiting if p["priority"] == "Normal"]
    ctx = {
        "queue_size":   len(actual_waiting),
        "emg_count":    len(actual_emg),
        "normal_count": len(actual_norm),
        "served_count": len(served_history),
        "state":        state,
        "patients":     actual_waiting,
        "served":       served_history,
        "dosbox_ok":    state.get("STATUS") != "DOSBOX_TIMEOUT",
    }
    return render_template("queue.html", **ctx)


@app.route("/queue/serve", methods=["POST"])
def serve_next():
    result = _asm_call("02")
    status = result.get("STATUS", "ERROR")
    
    if status == "DOSBOX_TIMEOUT":
        flash("Error: DOSBox emulator is not running! Cannot manually serve patient.", "error")
        return redirect(url_for("queue_view"))
        
    if status == "DELETE_OK":
        for p in patient_registry:
            if p["id"] not in [s["id"] for s in served_history]:
                p["served_time"] = datetime.now().strftime("%H:%M")
                p["in_service"] = False
                p["auto_served"] = False
                served_history.append(p)
                
                with _sched_lock:
                    for d in DOCTORS:
                        if d.get("current_patient") and d["current_patient"]["id"] == p["id"]:
                            d["current_patient"] = None
                            d["status"] = "Available"
                            d["free_at"] = None
                            d["service_mins"] = 0
                
                flash(f"✓ Patient {p['name']} served. ASM: {status} | Queue now: {result.get('QUEUE_SIZE',0)}", "success")
                break
    elif status == "QUEUE_EMPTY":
        flash("Queue is empty – no patients to serve.", "warning")
    else:
        flash(f"ASM Response: {status}", "info")
    return redirect(url_for("queue_view"))


@app.route("/queue/verify", methods=["POST"])
def verify_queue():
    """Call OP 04 – integrity check of the 8086 linked list."""
    result = _asm_call("04")
    status = result.get("STATUS", "ERROR")
    if "INTEGRITY_OK" in status:
        flash(f" 8086 Linked-list integrity PASSED. Queue size: {result.get('QUEUE_SIZE',0)}", "success")
    elif "CORRUPT" in status:
        flash(" 8086 Linked-list CORRUPT! Memory pointer walk failed.", "error")
    else:
        flash(f"ASM Response: {status}", "info")
    return redirect(url_for("queue_view"))


@app.route("/appointments", methods=["GET", "POST"])
def appt_view():
    if request.method == "POST":
        appt = {
            "id":     len(appointments) + 1,
            "name":   request.form.get("name","").strip(),
            "date":   request.form.get("appt_date",""),
            "time":   request.form.get("appt_time",""),
            "doctor": request.form.get("doctor",""),
            "reason": request.form.get("reason","").strip(),
            "status": "Scheduled",
        }
        appointments.append(appt)
        flash(f"Appointment booked for {appt['name']} on {appt['date']} at {appt['time']}.", "success")
        return redirect(url_for("appt_view"))
    return render_template("appointments.html", appointments=appointments, doctors=DOCTORS)


@app.route("/history")
def history():
    return render_template("history.html", served=served_history, all_patients=patient_registry)


@app.route("/analytics")
def analytics():
    state = _get_queue_state()
    actual_waiting = [p for p in patient_registry if not p.get("served_time") and not p.get("in_service")]
    ctx = {
        "total_registered": len(patient_registry),
        "total_served":     len(served_history),
        "emergencies":      sum(1 for p in patient_registry if p["priority"] == "Emergency"),
        "normals":          sum(1 for p in patient_registry if p["priority"] == "Normal"),
        "asm_queue_size":   len(actual_waiting),
        "asm_emg":          sum(1 for p in actual_waiting if p["priority"] == "Emergency"),
        "asm_served":       len(served_history),
        "patients":         patient_registry,
        "dosbox_ok":        state.get("STATUS") != "DOSBOX_TIMEOUT",
    }
    return render_template("analytics.html", **ctx)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "clear_registry":
            patient_registry.clear()
            served_history.clear()
            # Also reset all doctor scheduler state
            for _doc in DOCTORS:
                if _doc["status"] != "On Leave":
                    _doc["status"] = "Available"
                _doc["current_patient"] = None
                _doc["free_at"]         = None
                _doc["service_mins"]    = 0
            flash("Patient registry cleared. Doctor slots reset.", "info")
        elif action == "update_doctor":
            idx   = int(request.form.get("doc_idx", 0))
            newst = request.form.get("doc_status", "Available")
            if 0 <= idx < len(DOCTORS):
                DOCTORS[idx]["status"] = newst
                flash(f"Doctor status updated.", "success")
        return redirect(url_for("admin"))

    state = _get_queue_state()
    now = datetime.now()
    for doc in DOCTORS:
        if doc.get("current_patient") and doc["current_patient"].get("assign_time"):
            try:
                assign_dt = datetime.strptime(doc["current_patient"]["assign_time"], "%H:%M")
                assign_dt = assign_dt.replace(year=now.year, month=now.month, day=now.day)
                if assign_dt > now: # over midnight
                    assign_dt -= timedelta(days=1)
                doc["elapsed_mins"] = int((now - assign_dt).total_seconds() // 60)
            except:
                doc["elapsed_mins"] = 0
        else:
            doc["elapsed_mins"] = 0

    ctx = {
        "doctors":    DOCTORS,
        "shared_dir": SHARED_DIR,
        "cmd_exists": os.path.exists(CMD_PATH),
        "res_exists": os.path.exists(RES_PATH),
        "dosbox_ok":  state.get("STATUS") != "DOSBOX_TIMEOUT",
        "asm_state":  state,
        "patient_registry": patient_registry,
    }
    return render_template("admin.html", **ctx)


# ── JSON API endpoints (for JS polling / AJAX) ────────────────────────────

@app.route("/api/queue_state")
def api_queue_state():
    state = _get_queue_state()
    today_reg = [p for p in patient_registry if p["reg_date"] == str(date.today())]
    actual_waiting = [p for p in patient_registry if not p.get("served_time") and not p.get("in_service")]
    actual_emg = sum(1 for p in actual_waiting if p["priority"] == "Emergency")
    actual_norm = sum(1 for p in actual_waiting if p["priority"] == "Normal")
    return jsonify({
        "queue_size":  len(actual_waiting),
        "emg_count":   actual_emg,
        "normal_count":actual_norm,
        "served_count":len(served_history),
        "total_today": len(today_reg),
        "dosbox_ok":   state.get("STATUS") != "DOSBOX_TIMEOUT",
        "status":      state.get("STATUS", "UNKNOWN"),
    })


@app.route("/api/patients")
def api_patients():
    return jsonify(patient_registry)


@app.route("/api/scheduler_state")
def api_scheduler_state():
    """Live scheduler snapshot — polled by JS dashboard every 5 s."""
    now = datetime.now()
    assigned_ids = {d["current_patient"]["id"]
                    for d in DOCTORS if d.get("current_patient")}
    served_ids   = {s["id"] for s in served_history}

    docs_out = []
    for i, doc in enumerate(DOCTORS):
        entry = {
            "idx":             i,
            "name":            doc["name"],
            "dept":            doc["dept"],
            "status":          doc["status"],
            "slots":           doc["slots"],
            "current_patient": None,
            "remaining_secs":  0,
            "service_mins":    doc.get("service_mins", 0),
            "free_at":         "",
        }
        if doc.get("current_patient"):
            p = doc["current_patient"]
            entry["current_patient"] = {
                "id":       p["id"],
                "name":     p["name"],
                "priority": p["priority"],
                "pref_doc": p.get("pref_doc", ""),
            }
            if doc.get("free_at"):
                entry["remaining_secs"] = max(0, int((doc["free_at"] - now).total_seconds()))
                entry["free_at"]        = doc["free_at"].strftime("%H:%M")
        docs_out.append(entry)

    waiting_out = []
    for p in patient_registry:
        if p["id"] in served_ids or p["id"] in assigned_ids:
            continue
        try:
            reg_dt    = datetime.strptime(f"{p['reg_date']} {p['reg_time']}",
                                          "%Y-%m-%d %H:%M")
            wait_secs = max(0, int((now - reg_dt).total_seconds()))
        except ValueError:
            wait_secs = 0
        threshold_secs = ((WAIT_EMERGENCY_MINS if p["priority"] == "Emergency"
                           else WAIT_NORMAL_MINS) * 60)
        waiting_out.append({
            "id":             p["id"],
            "name":           p["name"],
            "priority":       p["priority"],
            "pref_doc":       p.get("pref_doc", ""),
            "wait_secs":      wait_secs,
            "threshold_secs": threshold_secs,
            "preempted":      p.get("preempted", False),
        })

    return jsonify({
        "doctors":           docs_out,
        "waiting":           waiting_out,
        "serve_normal_mins": SERVE_NORMAL_MINS,
        "serve_emg_mins":    SERVE_EMERGENCY_MINS,
        "wait_normal_mins":  WAIT_NORMAL_MINS,
        "wait_emg_mins":     WAIT_EMERGENCY_MINS,
    })


@app.route("/emu_ops")
def emu_ops():
    """Raw EMU operations panel for debugging / demo."""
    return render_template("emu_ops.html")


@app.route("/api/raw_asm", methods=["POST"])
def api_raw_asm():
    """Execute a raw ASM command directly — for the EMU ops panel."""
    data = request.json or {}
    op   = data.get("op", "03")
    a1   = data.get("a1", 0)
    a2   = data.get("a2", 0)
    a3   = data.get("a3", 0)
    a4   = data.get("a4", 0)
    result = _asm_call(op, a1, a2, a3, a4)
    return jsonify(result)


# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("  PQMS Flask Bridge — CIT Coimbatore M.Sc. Software Systems")
    print(f"  Shared folder: {SHARED_DIR}")
    print("  Make sure PQMS.exe is running in DOSBox!")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5000)