import base64
from datetime import datetime
import re
import sqlite3
import urllib.parse

import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components
from streamlit_qrcode_scanner import qrcode_scanner

from email_qr import generate_qr_png, send_qr_email

# 1. Page Configuration & Custom CSS
st.set_page_config(page_title="College Campus Event Hub", page_icon="🎓", layout="wide")

if "hide_streamlit_style" in globals() and hide_streamlit_style:
    st.markdown(hide_streamlit_style, unsafe_allow_html=True)

st.markdown(
    """
    <style>
    .metric-card {
        background-color: #ffffff;
        border-left: 5px solid #2563eb;
        padding: 18px;
        border-radius: 10px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
    }
    .event-card {
        background-color: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 24px;
        margin-bottom: 24px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
    }
    .badge-seats {
        background-color: #dbeafe;
        color: #1e40af;
        padding: 6px 12px;
        border-radius: 6px;
        font-weight: 600;
    }
    .badge-soldout {
        background-color: #fee2e2;
        color: #991b1b;
        padding: 6px 12px;
        border-radius: 6px;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 2. Database Setup & Auto-Migrations
conn = sqlite3.connect("events.db", check_same_thread=False)
c = conn.cursor()

c.execute(
    """
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        category TEXT,
        date TEXT,
        time TEXT,
        venue TEXT,
        description TEXT,
        image_url TEXT,
        capacity INTEGER DEFAULT 100,
        organizer TEXT DEFAULT 'Campus Student Council',
        speaker TEXT DEFAULT 'N/A'
    )
    """
)

c.execute(
    """
    CREATE TABLE IF NOT EXISTS rsvp (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id INTEGER,
        user_name TEXT,
        user_email TEXT,
        ticket_code TEXT,
        attended INTEGER DEFAULT 0,
        attended_at TEXT,
        registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
)

c.execute(
    """
    CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id INTEGER,
        user_name TEXT,
        rating INTEGER,
        comments TEXT,
        submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
)

# Safe migration for existing databases
c.execute("PRAGMA table_info(rsvp)")
rsvp_cols = [col[1] for col in c.fetchall()]
if "attended_at" not in rsvp_cols:
    c.execute("ALTER TABLE rsvp ADD COLUMN attended_at TEXT")

conn.commit()


# Helper Functions
def generate_google_calendar_url(title, description, venue, date_str, time_str):
    try:
        start_dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S")
    except Exception:
        start_dt = datetime.now()
    dates = f"{start_dt.strftime('%Y%m%dT%H%M%SZ')}/{start_dt.strftime('%Y%m%dT%H%M%SZ')}"
    params = {
        "action": "TEMPLATE",
        "text": title,
        "details": description,
        "location": venue,
        "dates": dates,
    }
    return f"https://calendar.google.com/calendar/render?{urllib.parse.urlencode(params)}"


def is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()))


def dispatch_qr_email(
    to_email: str, attendee_name: str, event_title: str, ticket_id: str, qr_bytes: bytes
) -> tuple[bool, str]:
    if "SMTP_EMAIL" not in st.secrets or "SMTP_APP_PASSWORD" not in st.secrets:
        return False, "SMTP credentials not configured in .streamlit/secrets.toml."

    smtp_email = str(st.secrets["SMTP_EMAIL"]).strip()
    smtp_password = "".join(str(st.secrets["SMTP_APP_PASSWORD"]).split())

    try:
        return send_qr_email(
            smtp_email=smtp_email,
            smtp_app_password=smtp_password,
            to_email=to_email,
            attendee_name=attendee_name,
            event_name=event_title,
            ticket_id=ticket_id,
            qr_png_bytes=qr_bytes,
        )
    except TypeError:
        return send_qr_email(
            to_email=to_email,
            attendee_name=attendee_name,
            event_title=event_title,
            ticket_id=ticket_id,
            qr_data=ticket_id,
        )


def show_registration_success(
    event_name: str,
    student_name: str,
    ticket_id: str,
    qr_bytes: bytes,
    is_existing: bool = False,
):
    if not is_existing:
        st.balloons()

    qr_b64 = base64.b64encode(qr_bytes).decode("utf-8") if qr_bytes else ""
    qr_img = (
        f'<img src="data:image/png;base64,{qr_b64}" alt="QR Ticket" '
        f'style="width:140px;height:140px;border-radius:12px;border:3px solid #22c55e;background:#fff;padding:6px;" />'
        if qr_b64
        else f'<div style="padding:14px 18px;border-radius:12px;background:#0f172a;border:1px dashed #38bdf8;color:#7dd3fc;font-family:monospace;">{ticket_id}</div>'
    )

    heading = "Pass Already Active!" if is_existing else f"Congratulations, {student_name}!"
    sub_label = "Existing RSVP Pass" if is_existing else "Registration Confirmed"
    confetti_script = (
        """
        <canvas id="confetti-canvas" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none;"></canvas>
        <script>
          (function() {
            const canvas = document.getElementById("confetti-canvas");
            if (!canvas) return;
            const ctx = canvas.getContext("2d");
            canvas.width = canvas.offsetWidth || 640;
            canvas.height = canvas.offsetHeight || 360;
            const colors = ["#4ade80", "#38bdf8", "#facc15", "#f472b6", "#a78bfa"];
            const pieces = Array.from({length: 60}, () => ({
              x: Math.random() * canvas.width,
              y: -20 - Math.random() * 140,
              w: 6 + Math.random() * 6,
              h: 4 + Math.random() * 5,
              vy: 1.8 + Math.random() * 3.2,
              vx: -1.5 + Math.random() * 3,
              rot: Math.random() * Math.PI,
              vr: -0.12 + Math.random() * 0.24,
              color: colors[Math.floor(Math.random() * colors.length)]
            }));
            let frames = 0;
            function draw() {
              ctx.clearRect(0, 0, canvas.width, canvas.height);
              pieces.forEach(p => {
                p.x += p.vx; p.y += p.vy; p.rot += p.vr;
                ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot);
                ctx.fillStyle = p.color; ctx.fillRect(-p.w/2, -p.h/2, p.w, p.h);
                ctx.restore();
              });
              if (++frames < 150) requestAnimationFrame(draw);
            }
            draw();
          })();
        </script>
        """
        if not is_existing
        else ""
    )

    html = f"""
    <div style="
      position:relative; overflow:hidden; border-radius:20px; padding:24px 20px;
      background: radial-gradient(circle at top, rgba(34,197,94,0.22), rgba(15,23,42,0.98) 65%);
      border:1px solid rgba(74,222,128,0.48); color:#f8fafc; text-align:center;
      font-family: system-ui, -apple-system, sans-serif;
      box-shadow: 0 20px 50px rgba(0,0,0,0.35);
      animation: popIn 0.42s cubic-bezier(0.22, 1, 0.36, 1) both;
    ">
      {confetti_script}
      <div style="position:relative;z-index:2;">
        <div style="
          width:54px;height:54px;margin:0 auto 10px;border-radius:50%;
          background:rgba(34,197,94,0.18);border:2px solid #4ade80;
          display:flex;align-items:center;justify-content:center;font-size:26px;
          animation: pulseRing 1.6s ease-out infinite;
        ">✓</div>
        <div style="font-size:12px;letter-spacing:1.6px;text-transform:uppercase;color:#4ade80;font-weight:700;">
          {sub_label}
        </div>
        <h2 style="margin:6px 0 4px;font-size:24px;font-weight:800;">{heading}</h2>
        <p style="margin:0 0 14px;color:#cbd5e1;font-size:14px;">
          Attendee: <strong style="color:#fff;">{student_name}</strong> · Event: <strong style="color:#fff;">{event_name}</strong>
        </p>
        <div style="display:flex;justify-content:center;margin-bottom:12px;">{qr_img}</div>
        <div style="
          display:inline-block;padding:6px 14px;border-radius:999px;
          background:rgba(255,255,255,0.10);font-size:12px;color:#e2e8f0;
        ">
          Ticket ID: <strong>{ticket_id}</strong>
        </div>
      </div>
    </div>
    <style>
      @keyframes popIn {{
        0% {{ opacity:0; transform:scale(0.84) translateY(18px); }}
        100% {{ opacity:1; transform:scale(1) translateY(0); }}
      }}
      @keyframes pulseRing {{
        0% {{ box-shadow:0 0 0 0 rgba(74,222,128,0.55); }}
        100% {{ box-shadow:0 0 0 16px rgba(74,222,128,0); }}
      }}
    </style>
    """
    components.html(html, height=365)


# Application Header
st.title("🎓 College Campus Event Hub")
st.caption("Discover, organize, and participate in campus events effortlessly.")

# 3. Admin Authentication (Hidden from normal students unless secret query param is used)
if "admin_logged_in" not in st.session_state:
    st.session_state["admin_logged_in"] = False

ADMIN_ACCESS_KEY = str(st.secrets.get("ADMIN_ACCESS_KEY", "shoaib2026"))
ADMIN_USERNAME = str(st.secrets.get("ADMIN_USERNAME", "admin"))
ADMIN_PASSWORD = str(st.secrets.get("ADMIN_PASSWORD", "admin123"))

query_admin_key = str(st.query_params.get("admin", ""))
show_admin_box = (query_admin_key == ADMIN_ACCESS_KEY) or st.session_state["admin_logged_in"]

st.sidebar.title("Navigation")

if show_admin_box:
    if not st.session_state["admin_logged_in"]:
        st.sidebar.subheader("🔒 Admin Login")
        admin_user = st.sidebar.text_input("Username", key="admin_u")
        admin_pass = st.sidebar.text_input("Password", type="password", key="admin_p")
        if st.sidebar.button("Login"):
            if admin_user == ADMIN_USERNAME and admin_pass == ADMIN_PASSWORD:
                st.session_state["admin_logged_in"] = True
                st.sidebar.success("Logged in successfully!")
                st.rerun()
            else:
                st.sidebar.error("Invalid credentials!")
    else:
        st.sidebar.success("Logged in as Admin")
        if st.sidebar.button("Logout"):
            st.session_state["admin_logged_in"] = False
            st.rerun()

menu_options = ["Dashboard & Browse", "Register / RSVP", "Submit Feedback"]
if st.session_state["admin_logged_in"]:
    menu_options.extend(["Add New Event", "Manage Events", "Analytics & CSV Export", "Attendance Scanner"])

choice = st.sidebar.radio("Go to", menu_options)

# 4. Feature: Dashboard & Browse
if choice == "Dashboard & Browse":
    c.execute("SELECT COUNT(*) FROM events")
    total_events = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM rsvp")
    total_rsvps = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM rsvp WHERE attended = 1")
    total_attended = c.fetchone()[0]

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(
            f"<div class='metric-card'><h4>Total Active Events</h4><h2>{total_events}</h2></div>",
            unsafe_allow_html=True,
        )
    with m2:
        st.markdown(
            f"<div class='metric-card'><h4>Total Registrations</h4><h2>{total_rsvps}</h2></div>",
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"<div class='metric-card'><h4>Checked-In</h4><h2>{total_attended}</h2></div>",
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            "<div class='metric-card'><h4>Platform Status</h4><h2>🟢 Live</h2></div>",
            unsafe_allow_html=True,
        )

    st.markdown("---")
    st.header("📌 Upcoming Campus Events")

    col1, col2 = st.columns([2, 1])
    with col1:
        search_term = st.text_input("🔍 Search Events (by Title, Venue, or Organizer)", "")
    with col2:
        category_filter = st.selectbox("Filter by Category", ["All", "Tech", "Cultural", "Sports", "Workshop"])

    query = "SELECT * FROM events WHERE (title LIKE ? OR venue LIKE ? OR organizer LIKE ?)"
    params = [f"%{search_term}%", f"%{search_term}%", f"%{search_term}%"]

    if category_filter != "All":
        query += " AND category = ?"
        params.append(category_filter)

    query += " ORDER BY date ASC"
    c.execute(query, params)
    events = c.fetchall()

    if not events:
        st.info("No matching events found!")
    else:
        for ev in events:
            c.execute("SELECT COUNT(*) FROM rsvp WHERE event_id = ?", (ev[0],))
            rsvp_count = c.fetchone()[0]
            capacity = ev[8] if len(ev) > 8 and ev[8] else 100
            seats_left = max(capacity - rsvp_count, 0)
            organizer = ev[9] if len(ev) > 9 and ev[9] else "Campus Student Council"
            speaker = ev[10] if len(ev) > 10 and ev[10] else "N/A"

            c.execute("SELECT AVG(rating), COUNT(*) FROM feedback WHERE event_id = ?", (ev[0],))
            rating_res = c.fetchone()
            avg_rating = rating_res[0]
            total_reviews = rating_res[1]

            with st.container():
                st.markdown("<div class='event-card'>", unsafe_allow_html=True)
                st.subheader(f"🎉 {ev[1]} ({ev[2]})")

                if avg_rating:
                    st.write(f"⭐ Average Rating: {round(avg_rating, 1)} / 5 ({total_reviews} reviews)")
                else:
                    st.write("⭐ Average Rating: No reviews yet")

                if ev[7]:
                    st.image(ev[7], width=400)

                c_a, c_b, c_c = st.columns(3)
                c_a.write(f"📅 Date: {ev[3]}")
                c_b.write(f"⏰ Time: {ev[4]}")
                c_c.write(f"📍 Venue: {ev[5]}")

                st.write(f"🎤 Speaker: {speaker} | 👥 Organizer: {organizer}")
                st.write(f"📝 {ev[6]}")

                cal_url = generate_google_calendar_url(ev[1], ev[6], ev[5], ev[3], ev[4])
                st.markdown(f"[📅 Add to Google Calendar]({cal_url})", unsafe_allow_html=True)

                if seats_left > 0:
                    st.markdown(
                        f"<span class='badge-seats'>🎟️ Seats Remaining: {seats_left} / {capacity}</span>",
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown("<span class='badge-soldout'>🚫 HOUSEFULL</span>", unsafe_allow_html=True)

                st.markdown("</div>", unsafe_allow_html=True)

# 5. Feature: Registration with QR Ticket Generation & Email Delivery
elif choice == "Register / RSVP":
    st.header("🎟️ Event Registration & QR Ticket")
    c.execute("SELECT id, title, capacity FROM events")
    event_list = c.fetchall()

    if not event_list:
        st.info("No active events for registration.")
    else:
        event_dict = {ev[1]: (ev[0], ev[2]) for ev in event_list}
        selected_title = st.selectbox("Select Event", list(event_dict.keys()))
        event_id, capacity = event_dict[selected_title]

        c.execute("SELECT COUNT(*) FROM rsvp WHERE event_id = ?", (event_id,))
        seats_left = max(capacity - c.fetchone()[0], 0)

        st.info(f"Available Seats: {seats_left} / {capacity}")

        with st.form("rsvp_form", clear_on_submit=False):
            user_name = st.text_input("Full Name*")
            user_email = st.text_input("Email*")
            submit_rsvp = st.form_submit_button("Generate Ticket & Register")

        if submit_rsvp:
            clean_name = user_name.strip()
            clean_email = user_email.strip().lower()

            if not clean_name or not clean_email:
                st.error("Please enter both Name and Email.")
            elif not is_valid_email(clean_email):
                st.error("Please enter a valid email address.")
            else:
                c.execute(
                    "SELECT ticket_code, user_name FROM rsvp WHERE event_id = ? AND LOWER(user_email) = ?",
                    (event_id, clean_email),
                )
                existing = c.fetchone()

                if existing:
                    ticket_code = existing[0]
                    display_name = existing[1] or clean_name
                    qr_bytes = generate_qr_png(ticket_code)
                    st.session_state["last_ticket"] = ticket_code
                    st.session_state["last_user"] = display_name
                    st.session_state["last_event"] = selected_title
                    st.session_state["last_qr_bytes"] = qr_bytes
                    st.session_state["last_is_existing"] = True
                    st.session_state["last_email_ok"] = False
                    st.session_state["last_email_msg"] = (
                        "Already registered for this event! Showing your existing pass below."
                    )
                elif seats_left <= 0:
                    st.error("🚫 Registration Closed! Event is Housefull.")
                else:
                    ticket_code = f"TICK-{event_id}-{int(datetime.now().timestamp())}"
                    c.execute(
                        "INSERT INTO rsvp (event_id, user_name, user_email, ticket_code) VALUES (?, ?, ?, ?)",
                        (event_id, clean_name, clean_email, ticket_code),
                    )
                    conn.commit()

                    qr_bytes = generate_qr_png(ticket_code)
                    email_ok, email_msg = dispatch_qr_email(
                        to_email=clean_email,
                        attendee_name=clean_name,
                        event_title=selected_title,
                        ticket_id=ticket_code,
                        qr_bytes=qr_bytes,
                    )

                    st.session_state["last_ticket"] = ticket_code
                    st.session_state["last_user"] = clean_name
                    st.session_state["last_event"] = selected_title
                    st.session_state["last_qr_bytes"] = qr_bytes
                    st.session_state["last_is_existing"] = False
                    st.session_state["last_email_ok"] = email_ok
                    st.session_state["last_email_msg"] = email_msg

        if "last_ticket" in st.session_state and "last_qr_bytes" in st.session_state:
            ticket_code = st.session_state["last_ticket"]
            qr_bytes = st.session_state["last_qr_bytes"]

            show_registration_success(
                event_name=st.session_state.get("last_event", selected_title),
                student_name=st.session_state.get("last_user", "Student"),
                ticket_id=ticket_code,
                qr_bytes=qr_bytes,
                is_existing=st.session_state.get("last_is_existing", False),
            )

            if st.session_state.get("last_email_ok"):
                st.success(st.session_state.get("last_email_msg", "QR code sent to your email successfully."))
            elif "last_email_msg" in st.session_state:
                st.warning(st.session_state["last_email_msg"])

            col_dl, col_clr = st.columns([2, 1])
            with col_dl:
                st.download_button(
                    label="📥 Download Ticket QR Code",
                    data=qr_bytes,
                    file_name=f"{ticket_code}.png",
                    mime="image/png",
                )
            with col_clr:
                if st.button("Register Another"):
                    for k in [
                        "last_ticket",
                        "last_user",
                        "last_event",
                        "last_qr_bytes",
                        "last_is_existing",
                        "last_email_ok",
                        "last_email_msg",
                    ]:
                        st.session_state.pop(k, None)
                    st.rerun()

# 6. Feature: Post-Event Ratings & Feedback
elif choice == "Submit Feedback":
    st.header("⭐ Post-Event Feedback")
    c.execute("SELECT id, title FROM events")
    events = c.fetchall()
    if not events:
        st.info("No events found.")
    else:
        event_opts = {ev[1]: ev[0] for ev in events}
        selected_ev = st.selectbox("Select Event to Rate", list(event_opts.keys()))

        with st.form("feedback_form", clear_on_submit=True):
            user_name = st.text_input("Your Name (Optional)")
            rating = st.slider("Rating (1 = Poor, 5 = Excellent)", 1, 5, 5)
            comments = st.text_area("Your Review / Feedback")
            fb_submit = st.form_submit_button("Submit Review")

            if fb_submit:
                c.execute(
                    "INSERT INTO feedback (event_id, user_name, rating, comments) VALUES (?, ?, ?, ?)",
                    (event_opts[selected_ev], user_name.strip() or "Anonymous", rating, comments.strip()),
                )
                conn.commit()
                st.success("Thank you for your feedback!")

# 7. Add New Event (Admin Only)
elif choice == "Add New Event" and st.session_state["admin_logged_in"]:
    st.header("➕ Create Professional Event")
    with st.form("add_form", clear_on_submit=True):
        col_t, col_c = st.columns(2)
        with col_t:
            title = st.text_input("Event Title*")
        with col_c:
            category = st.selectbox("Category", ["Tech", "Cultural", "Sports", "Workshop"])

        col_d, col_tm, col_cap = st.columns(3)
        with col_d:
            event_date = st.date_input("Event Date")
        with col_tm:
            event_time = st.time_input("Event Time")
        with col_cap:
            capacity = st.number_input("Total Seat Capacity", min_value=5, max_value=2000, value=100)

        venue = st.text_input("Venue / Location*")

        col_o, col_s = st.columns(2)
        with col_o:
            organizer = st.text_input("Organizer", "Campus Student Council")
        with col_s:
            speaker = st.text_input("Guest Speaker", "N/A")

        image_url = st.text_input("Poster Image Link/URL (Optional)")
        description = st.text_area("Event Description")
        submit = st.form_submit_button("Publish Event")

        if submit and title.strip() and venue.strip():
            c.execute(
                """
                INSERT INTO events (title, category, date, time, venue, description, image_url, capacity, organizer, speaker)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title.strip(),
                    category,
                    str(event_date),
                    str(event_time),
                    venue.strip(),
                    description.strip(),
                    image_url.strip(),
                    capacity,
                    organizer.strip(),
                    speaker.strip(),
                ),
            )
            conn.commit()
            st.success("Event Published!")
            st.rerun()

# 8. Manage Events (Admin Only)
elif choice == "Manage Events" and st.session_state["admin_logged_in"]:
    st.header("⚙️ Manage & Delete Events")
    c.execute("SELECT id, title FROM events")
    events = c.fetchall()
    if events:
        event_options = {ev[1]: ev[0] for ev in events}
        selected_label = st.selectbox("Select Event to Delete", list(event_options.keys()))
        if st.button("Delete Event", type="primary"):
            e_id = event_options[selected_label]
            c.execute("DELETE FROM events WHERE id=?", (e_id,))
            c.execute("DELETE FROM rsvp WHERE event_id=?", (e_id,))
            c.execute("DELETE FROM feedback WHERE event_id=?", (e_id,))
            conn.commit()
            st.success("Event deleted!")
            st.rerun()

# 9. Feature: Analytics Dashboard, Reviews & Export
elif choice == "Analytics & CSV Export" and st.session_state["admin_logged_in"]:
    st.header("📊 Interactive Analytics & Export")

    c.execute(
        """
        SELECT events.title as Event_Title, rsvp.user_name as Student_Name, rsvp.user_email as Email,
               rsvp.ticket_code as Ticket_ID, rsvp.attended as Attended_Status, rsvp.attended_at as Attended_At
        FROM rsvp JOIN events ON rsvp.event_id = events.id
        """
    )
    rsvps = c.fetchall()

    if rsvps:
        st.subheader("📋 Registrations Data")
        df = pd.DataFrame(
            rsvps,
            columns=["Event Title", "Student Name", "Email", "Ticket ID", "Attended Status", "Attended At"],
        )
        st.dataframe(df, width="stretch")
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("📥 Download Registrations (CSV)", data=csv, file_name="registrations.csv", mime="text/csv")
    else:
        st.info("No registration data available yet.")

    st.markdown("---")
    st.subheader("💬 Student Reviews & Ratings")
    c.execute(
        """
        SELECT events.title, feedback.user_name, feedback.rating, feedback.comments, feedback.submitted_at
        FROM feedback JOIN events ON feedback.event_id = events.id ORDER BY feedback.submitted_at DESC
        """
    )
    fb_data = c.fetchall()
    if fb_data:
        fb_df = pd.DataFrame(fb_data, columns=["Event Title", "Student Name", "Rating", "Comments", "Submitted At"])
        st.dataframe(fb_df, width="stretch")
    else:
        st.info("No feedback submitted yet.")

    st.markdown("---")
    st.subheader("📈 Event Category Distribution")
    c.execute("SELECT category, COUNT(*) FROM events GROUP BY category")
    cat_data = c.fetchall()
    if cat_data:
        cat_df = pd.DataFrame(cat_data, columns=["Category", "Count"])
        fig_pie = px.pie(cat_df, values="Count", names="Category", title="Events Distribution by Category")
        st.plotly_chart(fig_pie, width="stretch")

# 10. Feature: Attendance Scanner (Admin Only)
elif choice == "Attendance Scanner" and st.session_state["admin_logged_in"]:
    st.header("📷 Live Gate Attendance Camera Scanner")
    st.write("Scan the student's QR code using your device camera or enter manually below.")

    scanned_code = qrcode_scanner(key="qr_scanner")

    ticket_input = st.text_input("Manual Ticket ID Input (e.g., TICK-1-...)", value=scanned_code if scanned_code else "")

    if st.button("Verify & Mark Present") or scanned_code:
        raw_code = (scanned_code or ticket_input).strip().upper()
        if raw_code.startswith("TICKET-"):
            final_code = "TICK-" + raw_code[len("TICKET-") :]
        else:
            final_code = raw_code

        if final_code:
            c.execute(
                """
                SELECT id, user_name, attended, attended_at, ticket_code
                FROM rsvp
                WHERE UPPER(ticket_code) = ? OR UPPER(ticket_code) LIKE ?
                """,
                (final_code, f"%-{final_code}"),
            )
            record = c.fetchone()
            if record:
                matched_ticket = record[4]
                if record[2] == 1:
                    st.warning(
                        f"⚠️ Ticket already scanned! Student: {record[1]} (ID: {matched_ticket}, Time: {record[3] or 'N/A'})"
                    )
                else:
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    c.execute("UPDATE rsvp SET attended = 1, attended_at = ? WHERE id = ?", (now_str, record[0]))
                    conn.commit()
                    st.success(f"✅ Verified! Attendance marked for {record[1]} (ID: {matched_ticket}) at {now_str}")
            else:
                st.error(f"❌ Invalid Ticket ID! Searched for: {final_code}")
