"""Smart Hospital Bed Management: Streamlit screens.

Run (API must already be running in another terminal):
    streamlit run frontend/app.py
"""
import html
from collections import defaultdict
from datetime import datetime, timedelta

import streamlit as st

from api import ApiError, call, login

st.set_page_config(page_title="Smart Bed Management", page_icon="🏥", layout="wide")

STATUS_STYLE = {   # background, text colour, label  (the label is shown too, so colour is never the only signal)
    "free": ("#d8f3dc", "#1b4332", "FREE"),
    "reserved": ("#ffe8a3", "#5c4300", "RESERVED"),
    "occupied": ("#ffd0d0", "#6b0f0f", "OCCUPIED"),
    "cleaning": ("#d7e3fc", "#1d3557", "CLEANING"),
}
ZONE_COLOR = {"red": "#d62828", "yellow": "#f2b705", "green": "#2a9d8f"}
RISK_LABEL = {"low": "🟢 Low", "medium": "🟡 Medium", "high": "🔴 High"}
DISPOSITIONS = {
    "ward": "Ward admission (yellow zone)",
    "emergency": "Emergency / high-dependency (red zone)",
    "opd_daycare": "Outpatient / day-care, no bed (green zone)",
}
STAFF_REGISTRARS = ("reception", "nurse", "doctor")


# ------------------------------------------------------------------ helpers
def ist(iso: str | None) -> str:
    """Server times are UTC; show Indian Standard Time."""
    if not iso:
        return ""
    dt = datetime.fromisoformat(iso.replace("Z", "")) + timedelta(hours=5, minutes=30)
    return dt.strftime("%d %b, %I:%M %p")


def api(method: str, path: str, **kwargs):
    """Call the backend with the logged-in token. An expired login sends the user back to sign-in."""
    try:
        return call(method, path, token=st.session_state.get("token"), **kwargs)
    except ApiError as e:
        if e.status == 401:
            st.session_state.clear()
            st.session_state["flash"] = "Your session expired. Please sign in again."
            st.rerun()
        raise


def show_slip(slip: dict):
    zone = slip.get("zone_color")
    color = ZONE_COLOR.get(zone, "#888")
    if slip["status"] == "no_bed_needed":
        title = html.escape(slip.get("ward") or "Reception counter")
        place = "No bed needed"
    else:
        title = f"Floor {slip['floor']} · {html.escape(slip['ward'])}"
        place = f"Room {html.escape(slip['room_number'])} · Bed {slip['bed_number']}"
    hold = f"<div><b>Bed held until {slip['hold_until_ist']} (IST)</b></div>" if slip.get("hold_until_ist") else ""
    zone_text = f"{zone.upper()} ZONE" if zone else ""
    age_text = f", {slip['age']}" if slip.get("age") else ""
    st.markdown(
        f"""
<div style="border:3px solid {color};border-left:14px solid {color};border-radius:10px;padding:14px 18px;
            background:#ffffff;color:#111111;max-width:640px">
  <div style="font-size:0.8rem;letter-spacing:0.08em;color:#555">PATIENT SLIP · {zone_text}</div>
  <div style="font-size:1.3rem;font-weight:700">{html.escape(slip['patient_name'])}{age_text}</div>
  <div style="font-size:1.5rem;font-weight:700;margin-top:6px">{title}</div>
  <div style="font-size:1.8rem;font-weight:800">{place}</div>
  <div style="margin-top:8px">{html.escape(slip['directions'])}</div>
  {hold}
  <div style="margin-top:6px;color:#444">{html.escape(slip['note'])}</div>
</div>""",
        unsafe_allow_html=True,
    )


def bed_card(b: dict) -> str:
    bg, fg, label = STATUS_STYLE.get(b["status"], ("#eee", "#222", b["status"].upper()))
    lines = [f"<b>Bed {b['bed_number']}</b> · {label}"]
    if b.get("patient_name"):
        lines.append(html.escape(b["patient_name"]))
    if b.get("doctor_name"):
        lines.append("Dr: " + html.escape(b["doctor_name"]))
    if b.get("condition_note"):
        lines.append("<i>" + html.escape(b["condition_note"]) + "</i>")
    if b["status"] == "reserved" and b.get("reserved_until"):
        lines.append("Held until " + ist(b["reserved_until"]).split(", ")[-1])
    return (
        f'<div style="background:{bg};color:{fg};border-radius:8px;padding:8px 10px;margin-bottom:8px;'
        f'font-size:0.85rem;line-height:1.35">' + "<br>".join(lines) + "</div>"
    )


# -------------------------------------------------------------------- login
def show_login():
    st.title("🏥 Smart Hospital Bed Management")
    st.caption("Government hospital pilot · decision support only, staff confirm every decision")
    if st.session_state.get("flash"):
        st.warning(st.session_state.pop("flash"))
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        try:
            data = login(username.strip(), password)
            me = call("GET", "/auth/me", token=data["access_token"])
            st.session_state.update(
                token=data["access_token"], kind=data["kind"], role=data["role"],
                name=data["full_name"], user_id=me["id"],
            )
            st.rerun()
        except ApiError as e:
            st.error(e.detail)
    st.info("Demo logins (password `demo123`): reception1, nurse1, doctor1, bedmgr1, family1")


# ---------------------------------------------------------------- bed board
@st.fragment(run_every=10)
def bed_board():
    """Refreshes itself every 10 seconds."""
    try:
        beds = api("GET", "/beds")
    except ApiError as e:
        st.error(e.detail)
        return

    counts = defaultdict(int)
    for b in beds:
        counts[b["status"]] += 1
    cols = st.columns(4)
    for col, status in zip(cols, ["free", "reserved", "occupied", "cleaning"]):
        col.metric(status.title(), counts[status])

    wards: dict = {}
    for b in beds:
        wards.setdefault((b["ward"], b["floor"], b["zone_color"]), []).append(b)

    for (ward, floor, zone), items in wards.items():
        st.markdown(
            f"<h4 style='border-left:10px solid {ZONE_COLOR.get(zone, '#888')};padding-left:10px;margin-top:18px'>"
            f"{html.escape(ward)} · Floor {floor} · {zone.title()} zone</h4>",
            unsafe_allow_html=True,
        )
        rooms: dict = {}
        for b in items:
            rooms.setdefault(b["room_number"], []).append(b)
        for room, room_beds in rooms.items():
            st.caption(f"Room {room}")
            cols = st.columns(max(len(room_beds), 1))
            for col, b in zip(cols, room_beds):
                col.markdown(bed_card(b), unsafe_allow_html=True)


def page_bed_board():
    st.header("Live bed board")
    st.caption("Updates automatically every 10 seconds. Reserved beds return to free if the patient does not arrive in time.")
    bed_board()

    if st.session_state.role in ("bed_manager", "nurse"):
        st.divider()
        st.subheader("Beds being cleaned")
        try:
            cleaning = api("GET", "/beds", params={"status": "cleaning"})
        except ApiError as e:
            st.error(e.detail)
            return
        if not cleaning:
            st.write("No beds are waiting to be cleaned.")
        for b in cleaning:
            c1, c2 = st.columns([4, 1])
            c1.write(f"{b['ward']} · Room {b['room_number']} · Bed {b['bed_number']}")
            if c2.button("Mark clean", key=f"clean_{b['bed_id']}"):
                try:
                    api("POST", f"/beds/{b['bed_id']}/cleaned")
                    st.rerun()
                except ApiError as e:
                    st.error(e.detail)


# ------------------------------------------------- registration and triage
def vitals_text(r: dict) -> str:
    parts = []
    if r.get("heart_rate"):
        parts.append(f"HR {r['heart_rate']}")
    if r.get("systolic_bp") and r.get("diastolic_bp"):
        parts.append(f"BP {r['systolic_bp']}/{r['diastolic_bp']}")
    if r.get("resp_rate"):
        parts.append(f"RR {r['resp_rate']}")
    if r.get("spo2"):
        parts.append(f"SpO₂ {r['spo2']}%")
    if r.get("temperature_c"):
        parts.append(f"Temp {r['temperature_c']}°C")
    return " · ".join(parts) or "No vitals recorded"


def tab_patient():
    q = st.text_input("Search an existing patient by name or phone")
    try:
        results = api("GET", "/patients", params={"q": q})
    except ApiError as e:
        st.error(e.detail)
        results = []
    for p in results:
        c1, c2 = st.columns([4, 1])
        c1.write(f"**{p['full_name']}**, {p['age']}, {p['sex']} · {p.get('phone') or 'no phone'}")
        if c2.button("Select", key=f"sel_{p['id']}"):
            st.session_state["patient"] = p
            st.rerun()

    with st.expander("Register a new patient"):
        with st.form("register"):
            name = st.text_input("Full name")
            c1, c2 = st.columns(2)
            age = c1.number_input("Age", min_value=0, max_value=120, value=30)
            sex = c2.selectbox("Sex", ["male", "female", "other"])
            phone = st.text_input("Phone (optional)")
            address = st.text_input("Village / town (optional)")
            if st.form_submit_button("Register patient", type="primary"):
                try:
                    p = api("POST", "/patients", json={
                        "full_name": name.strip(), "age": int(age), "sex": sex,
                        "phone": phone.strip() or None, "address": address.strip() or None,
                    })
                    st.session_state["patient"] = p
                    st.rerun()
                except ApiError as e:
                    st.error(e.detail)

    patient = st.session_state.get("patient")
    if patient and st.session_state.role in ("reception", "nurse"):
        with st.expander(f"Give a family member access for {patient['full_name']}"):
            with st.form("family"):
                fname = st.text_input("Family member's name")
                relation = st.text_input("Relation (wife, son, ...)")
                fuser = st.text_input("Login username (letters/numbers)")
                fpass = st.text_input("Temporary password (min 6 characters)", type="password")
                consent = st.checkbox("The patient (or guardian) has agreed that this person may see the patient's status.")
                if st.form_submit_button("Create family login"):
                    try:
                        api("POST", f"/patients/{patient['id']}/family", json={
                            "full_name": fname.strip(), "relation": relation.strip(), "username": fuser.strip(),
                            "password": fpass, "consent_given": consent,
                        })
                        st.success(f"Family login '{fuser.strip()}' created. Tell them the username and password in person.")
                    except ApiError as e:
                        st.error(e.detail)


def tab_triage():
    patient = st.session_state.get("patient")
    if not patient:
        st.info("First select or register a patient in the 'Patient' tab.")
        return
    st.subheader(f"{patient['full_name']}, {patient['age']}, {patient['sex']}")

    try:
        history = api("GET", f"/patients/{patient['id']}/history")
        if history["admissions"]:
            st.caption("Past admissions")
            st.dataframe(
                [{"Status": a["status"], "Ward": a["ward"], "Diagnosis": a["diagnosis"],
                  "Admitted": ist(a["admitted_at"]), "Discharged": ist(a["discharged_at"])}
                 for a in history["admissions"]],
                hide_index=True,
            )
        else:
            st.caption("No earlier admissions on record.")
    except ApiError as e:
        st.error(e.detail)

    with st.form("triage"):
        complaint = st.text_area("Main complaint")
        st.caption("Enter 0 for any vital you could not measure.")
        c = st.columns(3)
        hr = c[0].number_input("Heart rate (/min)", 0, 250, 0)
        sys_bp = c[1].number_input("Systolic BP", 0, 300, 0)
        dia_bp = c[2].number_input("Diastolic BP", 0, 200, 0)
        c = st.columns(3)
        rr = c[0].number_input("Breathing rate (/min)", 0, 80, 0)
        spo2 = c[1].number_input("SpO₂ (%)", 0, 100, 0)
        temp = c[2].number_input("Temperature (°C)", 0.0, 45.0, 0.0, step=0.1)
        if st.form_submit_button("Save triage record", type="primary"):
            payload = {"patient_id": patient["id"], "complaint": complaint.strip()}
            for key, value in [("heart_rate", hr), ("systolic_bp", sys_bp), ("diastolic_bp", dia_bp),
                               ("resp_rate", rr), ("spo2", spo2), ("temperature_c", temp)]:
                if value:
                    payload[key] = value
            try:
                rec = api("POST", "/triage", json=payload)
                st.success(f"Saved (triage #{rec['id']}). A nurse or doctor now confirms the decision in the 'Waiting for decision' tab.")
            except ApiError as e:
                st.error(e.detail)


def tab_pending():
    if st.session_state.get("last_slip"):
        st.success("Decision confirmed. Give this slip to the patient:")
        show_slip(st.session_state["last_slip"])
        if st.button("Done, clear slip"):
            st.session_state.pop("last_slip")
            st.rerun()
        st.divider()

    if st.button("Refresh list"):
        st.rerun()
    try:
        pending = api("GET", "/triage/pending")
    except ApiError as e:
        st.error(e.detail)
        return
    if not pending:
        st.write("Nobody is waiting for a decision.")
    can_confirm = st.session_state.role in ("nurse", "doctor")
    if pending and not can_confirm:
        st.info("Only a nurse or doctor can confirm where a patient goes.")

    for r in pending:
        title = f"#{r['id']} · {r['patient_name']}, {r['age']}/{r['sex']} · waiting since {ist(r['created_at'])}"
        with st.expander(title, expanded=can_confirm):
            st.write(f"**Complaint:** {r['complaint']}")
            st.write(f"**Vitals:** {vitals_text(r)}")
            if can_confirm:
                choice = st.radio("Where should this patient go?", list(DISPOSITIONS), format_func=DISPOSITIONS.get,
                                  key=f"disp_{r['id']}")
                if st.button("Confirm and reserve", key=f"conf_{r['id']}", type="primary"):
                    try:
                        st.session_state["last_slip"] = api("POST", f"/triage/{r['id']}/decide", json={"disposition": choice})
                        st.rerun()
                    except ApiError as e:
                        st.error(e.detail)


def page_registration():
    st.header("Registration and triage")
    t1, t2, t3 = st.tabs(["1 · Patient", "2 · Triage", "3 · Waiting for decision"])
    with t1:
        tab_patient()
    with t2:
        tab_triage()
    with t3:
        tab_pending()


# --------------------------------------------------------------- ward round
def page_ward_round():
    st.header("Ward round")
    try:
        rows = api("GET", "/admissions/active")
    except ApiError as e:
        st.error(e.detail)
        return
    if not rows:
        st.write("No patients in beds right now.")
        return

    ward_names = sorted({r["ward"] for r in rows})
    chosen = st.selectbox("Ward", ["All wards"] + ward_names)
    role = st.session_state.role

    by_ward: dict = {}
    for r in rows:
        if chosen in ("All wards", r["ward"]):
            by_ward.setdefault(r["ward"], []).append(r)

    for ward, items in by_ward.items():
        st.subheader(f"{ward} ({len(items)})")
        for r in items:
            aid = r["admission_id"]
            risk = RISK_LABEL.get(r["risk_level"], "not scored")
            label = f"Room {r['room_number']} · Bed {r['bed_number']} — {r['patient_name']}, {r['age']} · {r['status'].upper()} · Risk: {risk}"
            with st.expander(label):
                st.write(f"**Diagnosis:** {r['diagnosis'] or 'not entered'}")
                st.write(f"**Condition:** {r['condition_note'] or 'not entered'}")
                st.write(f"**Doctor:** {r['doctor_name'] or 'not assigned'}")

                if r["status"] == "reserved":
                    st.write(f"Bed held until {ist(r['reserved_until'])}")
                    b1, b2 = st.columns(2)
                    if role in ("nurse", "bed_manager", "reception") and b1.button("Patient arrived", key=f"arr_{aid}"):
                        try:
                            api("POST", f"/admissions/{aid}/arrive")
                            st.rerun()
                        except ApiError as e:
                            st.error(e.detail)
                    if b2.button("Cancel reservation", key=f"can_{aid}"):
                        try:
                            api("POST", f"/admissions/{aid}/cancel")
                            st.rerun()
                        except ApiError as e:
                            st.error(e.detail)

                if role == "doctor":
                    with st.form(f"doc_{aid}"):
                        dx = st.text_input("Diagnosis", value=r["diagnosis"] or "")
                        note = st.text_input("Condition note (staff)", value=r["condition_note"] or "")
                        mine = st.checkbox("I am the doctor in charge", value=(r["doctor_name"] == st.session_state.name))
                        if st.form_submit_button("Save"):
                            payload = {"diagnosis": dx.strip() or None, "condition_note": note.strip() or None}
                            if mine:
                                payload["doctor_id"] = st.session_state.user_id
                            try:
                                api("PATCH", f"/admissions/{aid}", json=payload)
                                st.rerun()
                            except ApiError as e:
                                st.error(e.detail)

                    with st.form(f"upd_{aid}", clear_on_submit=True):
                        msg = st.text_area("Update for the family (they will see exactly this text)")
                        label_choice = st.selectbox("Risk label shown to the family", ["(none)", "low", "medium", "high"])
                        if st.form_submit_button("Send to family"):
                            try:
                                api("POST", f"/admissions/{aid}/updates", json={
                                    "message": msg.strip(),
                                    "risk_label": None if label_choice == "(none)" else label_choice,
                                })
                                st.success("Update sent to the family.")
                            except ApiError as e:
                                st.error(e.detail)

                    if r["status"] == "admitted":
                        sure = st.checkbox("Yes, discharge this patient", key=f"sure_{aid}")
                        if st.button("Discharge", key=f"dis_{aid}", disabled=not sure):
                            try:
                                api("POST", f"/admissions/{aid}/discharge")
                                st.rerun()
                            except ApiError as e:
                                st.error(e.detail)


# ------------------------------------------------------ clinical assistant
def page_assistant():
    st.header("Clinical assistant (decision support)")
    st.warning(
        "Answers come only from the guideline documents loaded in this system, and the sources are shown. "
        "This is not a diagnosis and the nurse or doctor decides. "
        "Do NOT type patient names or phone numbers."
    )
    try:
        status = api("GET", "/assistant/status")
    except ApiError as e:
        st.error(e.detail)
        return

    with st.expander("Documents the assistant can use"):
        if status["documents"]:
            for d in status["documents"]:
                st.write(f"• {d['name']} ({d['passages']} passages)")
        else:
            st.write("No documents loaded. Put files in the `knowledge` folder and restart the API.")
    if not status["llm_configured"]:
        st.error("The AI key is not set on the server (GEMINI_API_KEY and GEMINI_MODEL). Questions will not work yet.")

    try:
        pending = api("GET", "/triage/pending")
    except ApiError:
        pending = []
    options = {None: "No patient, general question"}
    for r in pending:
        options[r["id"]] = f"#{r['id']} · {r['age']}/{r['sex']} · {r['complaint'][:40]}"

    with st.form("ask_assistant"):
        question = st.text_area("Your question", placeholder="Example: How long is a reserved bed held if the patient does not arrive?")
        choice = st.selectbox(
            "Attach a waiting patient's age, sex, complaint and vitals (the name is never sent)",
            list(options), format_func=options.get,
        )
        asked = st.form_submit_button("Ask", type="primary")

    if asked:
        if len(question.strip()) < 5:
            st.error("Please type a longer question.")
            return
        with st.spinner("Searching the documents..."):
            try:
                result = api("POST", "/assistant/ask", json={"question": question.strip(), "triage_id": choice})
            except ApiError as e:
                st.error(e.detail)
                return
        if result["answered"]:
            st.success(result["answer"])
        else:
            st.info(result["answer"])
        st.caption(result["disclaimer"])
        if result["sources"]:
            st.subheader("Sources")
            for s in result["sources"]:
                where = f"{s['document']}, page {s['page']}" if s.get("page") else s["document"]
                with st.expander(f"[{s['number']}] {where} (match {s['score']})"):
                    st.write(s["excerpt"] + " ...")


# -------------------------------------------------------------- family view
def page_family():
    st.header("Your patient")
    try:
        d = api("GET", "/family/my-patient")
    except ApiError as e:
        st.error(e.detail)
        return

    st.subheader(d["patient_name"])
    if not d.get("ward"):
        st.info("The patient is not in a bed at the moment.")
    else:
        status_text = "In the bed" if d["admission_status"] == "admitted" else "Bed reserved, patient on the way"
        slip = {
            "patient_name": d["patient_name"], "age": None, "status": d["admission_status"], "zone_color": d["zone_color"],
            "floor": d["floor"], "ward": d["ward"], "room_number": d["room_number"], "bed_number": d["bed_number"],
            "directions": d["directions"] or "", "note": status_text, "hold_until_ist": None,
        }
        show_slip(slip)
        st.write(f"**Doctor in charge:** {d['doctor_name'] or 'not assigned yet'}")
        st.write(f"**Current level:** {RISK_LABEL.get(d['current_risk_label'], 'The doctor has not set a level yet')}")

    st.subheader("Updates from the doctor")
    if not d["updates"]:
        st.write("No updates yet.")
    for u in d["updates"]:
        with st.container(border=True):
            st.write(u["message"])
            level = RISK_LABEL.get(u["risk_label"], "")
            st.caption(f"{u['doctor_name']} · {ist(u['created_at'])} {('· ' + level) if level else ''}")
    st.caption("These messages are written by the doctor. For anything urgent, please ask the nurse on duty.")


# --------------------------------------------------------------------- main
def main():
    if "token" not in st.session_state:
        show_login()
        return

    st.sidebar.markdown(f"**{st.session_state.name}**")
    st.sidebar.caption(f"Role: {st.session_state.role}")
    if st.session_state.kind == "family":
        pages = ["My patient"]
    else:
        pages = ["Bed board", "Ward round"]
        if st.session_state.role in STAFF_REGISTRARS:
            pages.insert(1, "Registration and triage")
        if st.session_state.role in ("nurse", "doctor"):
            pages.append("Clinical assistant")
    page = st.sidebar.radio("Go to", pages)
    if st.sidebar.button("Sign out"):
        st.session_state.clear()
        st.rerun()

    if page == "My patient":
        page_family()
    elif page == "Bed board":
        page_bed_board()
    elif page == "Registration and triage":
        page_registration()
    elif page == "Ward round":
        page_ward_round()
    elif page == "Clinical assistant":
        page_assistant()


main()
