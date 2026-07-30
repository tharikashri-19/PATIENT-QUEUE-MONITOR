# PATIENT QUEUE MONITORING SYSTEM
CIT Coimbatore — M.Sc Software Systems

## HOW TO RUN

### STEP 1 — Compile PQMS.ASM (REQUIRED — do this first)
1. Open EMU8086
2. Open  emu/PQMS.ASM
3. Click Compile + Run → this creates a new PQMS.exe in emu/
4. Close EMU8086

The new PQMS.exe contains a built-in polling loop — it never exits.

### STEP 2 — Open DOSBox and type exactly:
    mount c c:\pqms_dosbox\emu
    c:
    pqms.exe

You will see:
    PQMS 8086 - DOSBox Bridge Running...
    Watching C:\SHARED\CMD.TXT for Flask commands.
    Keep this window open!

It will stay here waiting. DO NOT close DOSBox.

### STEP 3 — Run Flask (new terminal)
    pip install flask
    cd pqms_dosbox
    python app.py

### STEP 4 — Open browser
    http://localhost:5000

When you register a patient, DOSBox will show:
    CMD:INSERT_OK
    CMD:INSERT_OK
    ...

## WHY YOU NEED TO RECOMPILE
The old PQMS.exe ran once and exited.
The new PQMS.ASM has a built-in POLL_LOOP that:
  - Checks if CMD.TXT exists (INT 21H AX=4300H)
  - If not found → jumps back to check again (never exits)
  - If found → reads it, runs the queue operation,
               writes RESULT.TXT, deletes CMD.TXT,
               then loops back to wait for next command
