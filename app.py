# app.py - הקובץ הראשי של אתר FITTAU (Flask).
# כאן מוגדרים כל הדפים (routes) של האתר.
import os
import time
from datetime import date, datetime, timedelta

# השרת בענן עובד לפי UTC. מגדירים שעון ישראל כדי ש-date.today() ו-datetime.now() יהיו נכונים
os.environ["TZ"] = "Asia/Jerusalem"
if hasattr(time, "tzset"):  # tzset קיים רק בלינוקס/מק, ב-Windows מדלגים
    time.tzset()

import mysql.connector
from flask import Flask, redirect, render_template, request, session, url_for
from flask_session import Session

import db

# פרטי בסיס הנתונים: בשרת בענן הם מגיעים ממשתני סביבה (DB_HOST וכו'),
# ובמחשב המקומי מהקובץ config.py (לא נשמר ב-GitHub)
if os.environ.get("DB_HOST"):
    DB_CONFIG = {
        "host": os.environ["DB_HOST"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "database": os.environ["DB_NAME"],
    }
else:
    import config
    DB_CONFIG = config.DB_CONFIG

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config["DB_CONFIG"] = DB_CONFIG
db.init_app(app)

# הגדרות Session כמו בתרגול 5: המשתמש המחובר נשמר בקבצים בתיקייה flask_session
app.config.update(
    SESSION_TYPE="filesystem",
    SESSION_FILE_DIR=os.path.join(BASE_DIR, "flask_session"),
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=60),
    SESSION_REFRESH_EACH_REQUEST=True,
)
Session(app)


# ---------------------------------------------------------------
# דף הבית
# ---------------------------------------------------------------

@app.route("/")
def homepage():
    # מי שלא מחובר רואה את דף הנחיתה של הסטודיו
    if not session.get("user_id"):
        return landing()

    if session["role"] == "manager":
        # כמה מתאמנים ממתינים לאישור, כדי להציג בכרטיס של אישור משתמשים
        pending = db.query_one("SELECT COUNT(*) AS amount FROM Trainees WHERE is_approved = FALSE")
        return render_template("manager_home.html", pending_count=pending["amount"])

    # מתאמן: דף הבית מציג סטטוס, אימונים קרובים וקישורים לשאר הדפים
    return trainee_home(session["user_id"])


def landing():
    """דף הנחיתה: מה שמבקר שלא מחובר רואה. מציג את הסטודיו, סוגי האימונים והמחירים מה-DB."""
    special_types = db.query("SELECT type_name, difficulty FROM SpecialTypes "
                             "ORDER BY difficulty, type_name")
    plans = db.query("SELECT plan_name, duration_months, price FROM SubscriptionPlans "
                     "ORDER BY duration_months")
    trainers = db.query_one("SELECT COUNT(*) AS amount FROM Trainers WHERE removal_date IS NULL")
    return render_template("landing.html", special_types=special_types, plans=plans,
                           trainers_count=trainers["amount"])


# ---------------------------------------------------------------
# התחברות והתנתקות
# ---------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        # קודם מחפשים בטבלת המנהלים, ואם לא נמצא - בטבלת המתאמנים
        manager = db.query_one(
            "SELECT manager_id, first_name FROM Managers WHERE email = %s AND password = %s",
            (email, password))
        if manager:
            session["user_id"] = manager["manager_id"]
            session["role"] = "manager"
            session["first_name"] = manager["first_name"]
            return redirect(url_for("homepage"))

        trainee = db.query_one(
            "SELECT trainee_id, first_name FROM Trainees WHERE email = %s AND password = %s",
            (email, password))
        if trainee:
            session["user_id"] = trainee["trainee_id"]
            session["role"] = "trainee"
            session["first_name"] = trainee["first_name"]
            return redirect(url_for("homepage"))

        return render_template("login.html", error="דוא\"ל או סיסמה שגויים.", email=email)

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()  # מוחק את כל הפרטים של המשתמש המחובר
    return redirect(url_for("homepage"))  # חוזרים לדף הנחיתה


# ---------------------------------------------------------------
# רישום מתאמן חדש
# ---------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # קוראים את כל השדות מהטופס
        form = {
            "trainee_id": request.form.get("trainee_id", "").strip(),
            "first_name": request.form.get("first_name", "").strip(),
            "last_name": request.form.get("last_name", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "birth_date": request.form.get("birth_date", ""),
            "email": request.form.get("email", "").strip().lower(),
            "password": request.form.get("password", ""),
            "city": request.form.get("city", "").strip(),
            "street": request.form.get("street", "").strip(),
            "house_number": request.form.get("house_number", "").strip(),
        }
        # תיבת סימון: אם סומנה, הערך שלה "on"; אם לא - היא לא נשלחת בכלל
        health_signed = request.form.get("health_declaration") == "on"

        error = check_registration(form)
        if error:
            # מחזירים את הטופס עם הודעת השגיאה ועם מה שהמשתמש כבר מילא
            return render_template("register.html", error=error, form=form,
                                   health_signed=health_signed, max_birth_date=latest_birth_date())

        db.insert(
            """INSERT INTO Trainees (trainee_id, first_name, last_name, phone, birth_date,
                   email, password, city, street, house_number, registration_date,
                   health_declaration_signed, is_approved)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)""",
            (form["trainee_id"], form["first_name"], form["last_name"], form["phone"],
             form["birth_date"], form["email"], form["password"], form["city"],
             form["street"], form["house_number"], date.today(), health_signed))

        return render_template("login.html",
                               message="נרשמת בהצלחה! אפשר להתחבר. "
                                       "לפני רכישת מנוי, מנהל צריך לאשר את הרישום.",
                               email=form["email"])

    return render_template("register.html", form={}, health_signed=False,
                           max_birth_date=latest_birth_date())


MIN_AGE = 16  # הנחה שלנו: הגיל המינימלי להרשמה לסטודיו
PHONE_ERROR = "מספר טלפון צריך להתחיל ב-0 ולהכיל 9 או 10 ספרות, למשל 050-1234567."


def is_valid_phone(phone):
    """מספר ישראלי: מתחיל ב-0, ובו 9 או 10 ספרות (מותר מקף)."""
    digits = phone.replace("-", "")
    return digits.isdigit() and digits.startswith("0") and len(digits) in (9, 10)


# האורך המרבי של כל שדה טקסט, כמו שהוא מוגדר בטבלאות: שם השדה -> (השם בעברית, מספר תווים)
MAX_LENGTHS = {
    "first_name": ("השם הפרטי", 30),
    "last_name": ("שם המשפחה", 30),
    "email": ("הדוא\"ל", 100),
    "password": ("הסיסמה", 255),
    "city": ("שם העיר", 30),
    "street": ("שם הרחוב", 50),
    "house_number": ("מספר הבית", 10),
    "type_name": ("שם סוג האימון", 50),
}


def check_lengths(form):
    """בודק שאין שדה ארוך ממה שהטבלה יכולה לשמור. מחזיר הודעת שגיאה, או None אם הכול תקין."""
    for field, (label, limit) in MAX_LENGTHS.items():
        if field in form and len(form[field]) > limit:
            return f"{label}: הטקסט ארוך מדי, אפשר עד {limit} תווים."
    return None


def latest_birth_date():
    """תאריך הלידה המאוחר ביותר שמותר, כטקסט YYYY-MM-DD (מי שמלאו לו היום MIN_AGE)."""
    return add_months(date.today(), -12 * MIN_AGE).isoformat()


def check_registration(form):
    """בודק את פרטי הרישום. מחזיר הודעת שגיאה, או None אם הכול תקין."""
    for value in form.values():
        if value == "":
            return "יש למלא את כל השדות."
    if not (form["trainee_id"].isdigit() and len(form["trainee_id"]) == 9):
        return "תעודת זהות צריכה להיות 9 ספרות."
    if not is_valid_phone(form["phone"]):
        return PHONE_ERROR
    if check_lengths(form):
        return check_lengths(form)
    if len(form["password"]) < 6:
        return "הסיסמה צריכה להיות באורך 6 תווים לפחות."
    if form["birth_date"] > latest_birth_date():
        return f"ההרשמה לסטודיו היא מגיל {MIN_AGE}. כדאי לבדוק את תאריך הלידה."

    # תעודת זהות ודוא"ל ייחודיים לכל המשתמשים: גם מתאמנים וגם מנהלים
    taken_id = db.query_one(
        """SELECT trainee_id FROM Trainees WHERE trainee_id = %s
           UNION
           SELECT manager_id FROM Managers WHERE manager_id = %s""",
        (form["trainee_id"], form["trainee_id"]))
    if taken_id:
        return "תעודת הזהות הזו כבר רשומה במערכת."
    taken_email = db.query_one(
        """SELECT email FROM Trainees WHERE email = %s
           UNION
           SELECT email FROM Managers WHERE email = %s""",
        (form["email"], form["email"]))
    if taken_email:
        return "כתובת הדוא\"ל הזו כבר רשומה במערכת."
    return None


# ---------------------------------------------------------------
# מנוי: חישוב תקופות, סטטוס, רכישה והצהרת בריאות
# ---------------------------------------------------------------

@app.template_filter("money")
def money(amount):
    """מציג סכום עם פסיק לאלפים, ובלי .00 כשהסכום שלם: 3500.00 -> 3,500 ₪"""
    if amount == int(amount):
        return f"{int(amount):,} ₪"
    return f"{amount:,.2f} ₪"


def days_in_month(year, month):
    """כמה ימים יש בחודש: היום הראשון של החודש הבא פחות יום אחד (רק עם datetime)."""
    if month == 12:
        first_of_next = date(year + 1, 1, 1)
    else:
        first_of_next = date(year, month + 1, 1)
    return (first_of_next - timedelta(days=1)).day


def add_months(start, months):
    """מחזיר את התאריך שנמצא months חודשים אחרי start (למשל 15.01 + 1 = 15.02).
    אם אין יום כזה בחודש (למשל 31.01 + 1), לוקחים את היום האחרון בחודש."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    last_day = days_in_month(year, month)
    return date(year, month, min(start.day, last_day))


def get_subscription_periods(trainee_id):
    """מחשב את תקופת התוקף של כל מנוי שהמתאמן רכש, לפי סדר הרכישה.
    הכלל: מנוי מתחיל ביום הרכישה, או ביום שאחרי סיום התקופה האחרונה שנרכשה
    (המאוחר מביניהם). מנוי של N חודשים נגמר יום לפני אותו תאריך אחרי N חודשים."""
    purchases = db.query(
        """SELECT p.purchase_datetime, p.plan_name, p.amount_paid, s.duration_months
           FROM SubscriptionPurchases AS p
           JOIN SubscriptionPlans AS s ON p.plan_name = s.plan_name
           WHERE p.trainee_id = %s
           ORDER BY p.purchase_datetime""",
        (trainee_id,))

    periods = []
    last_end = None  # סוף התקופה האחרונה שחושבה עד עכשיו
    for p in purchases:
        purchase_day = p["purchase_datetime"].date()
        start = purchase_day
        if last_end is not None and last_end >= purchase_day:
            start = last_end + timedelta(days=1)  # ממשיך מיד אחרי המנוי הקודם
        end = add_months(start, p["duration_months"]) - timedelta(days=1)
        periods.append({"plan_name": p["plan_name"], "purchase_date": purchase_day,
                        "amount_paid": p["amount_paid"], "start": start, "end": end})
        last_end = end
    return periods


def get_subscription_status(trainee_id):
    """מרכז את כל מה שצריך לדעת על המנוי של המתאמן היום."""
    trainee = db.query_one(
        """SELECT is_approved, health_declaration_signed
           FROM Trainees WHERE trainee_id = %s""",
        (trainee_id,))
    today = date.today()
    periods = get_subscription_periods(trainee_id)

    # התקופה שמכסה את היום (אם יש), ותקופות שעוד לא התחילו
    current = None
    for period in periods:
        if period["start"] <= today <= period["end"]:
            current = period
    future = [period for period in periods if period["start"] > today]

    # מנוי "בתוקף" = יש תקופה שמכסה את היום, וגם הצהרת בריאות חתומה
    is_valid = current is not None and trainee["health_declaration_signed"]
    return {
        "is_approved": trainee["is_approved"],
        "health_signed": trainee["health_declaration_signed"],
        "current": current,
        "future": future,
        "periods": periods,
        "is_valid": is_valid,
    }


def has_valid_subscription(trainee_id):
    """האם למתאמן יש היום מנוי בתוקף (תקופה פעילה + הצהרת בריאות חתומה)."""
    return get_subscription_status(trainee_id)["is_valid"]


def is_date_covered(trainee_id, day):
    """האם אחת מתקופות המנוי של המתאמן (גם תקופה עתידית שכבר נרכשה) מכסה את התאריך day."""
    for period in get_subscription_periods(trainee_id):
        if period["start"] <= day <= period["end"]:
            return True
    return False


def next_start_date(trainee_id):
    """מאיזה תאריך יתחיל מנוי שיירכש עכשיו."""
    periods = get_subscription_periods(trainee_id)
    today = date.today()
    if periods and periods[-1]["end"] >= today:
        return periods[-1]["end"] + timedelta(days=1)
    return today


def get_plans_to_buy(trainee_id):
    """מסלולי המנוי, ולכל מסלול מתי יתחיל ויסתיים אם יירכש עכשיו."""
    plans = db.query("SELECT plan_name, duration_months, price FROM SubscriptionPlans "
                     "ORDER BY duration_months")
    start = next_start_date(trainee_id)
    for plan in plans:
        plan["start"] = start
        plan["end"] = add_months(start, plan["duration_months"]) - timedelta(days=1)
    return plans


def trainee_page(page, message=None, error=None, day=None):
    """מחזיר את המתאמן לאחד הדפים שלו (schedule / my_workouts / subscription) עם הודעה.
    day = איזה יום להציג בלוח (כדי לחזור לאותו יום אחרי הרשמה)."""
    return redirect(url_for(page, message=message, error=error, day=day))


@app.route("/subscription")
def subscription():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    return render_template("trainee_subscription.html",
                           status=get_subscription_status(trainee_id),
                           plans=get_plans_to_buy(trainee_id),
                           message=request.args.get("message"), error=request.args.get("error"))


@app.route("/subscription/buy", methods=["POST"])
def buy_subscription():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    # רק מתאמן שמנהל אישר יכול לרכוש מנוי
    trainee = db.query_one("SELECT is_approved FROM Trainees WHERE trainee_id = %s",
                           (trainee_id,))
    if not trainee["is_approved"]:
        return trainee_page("subscription", error="אי אפשר לרכוש מנוי לפני אישור מנהל.")

    # get_plans_to_buy מחזירה לכל מסלול גם מתי הוא יתחיל ויסתיים
    plan = None
    for p in get_plans_to_buy(trainee_id):
        if p["plan_name"] == request.form.get("plan_name"):
            plan = p
    if plan is None:
        return trainee_page("subscription", error="מסלול לא קיים.")

    # קודם מציגים מסך תשלום. הרכישה נשמרת רק אחרי שהטופס שבו נשלח
    if request.form.get("confirm_payment") != "yes":
        return render_template("trainee_payment.html", kind="plan", plan=plan, price=plan["price"])

    # הסכום ששולם = המחיר של המסלול ברגע הרכישה (נשמר גם אם המחיר ישתנה אחר כך)
    saved = db.insert_unique(
        """INSERT INTO SubscriptionPurchases (trainee_id, purchase_datetime, plan_name, amount_paid)
           VALUES (%s, %s, %s, %s)""",
        (trainee_id, datetime.now().replace(microsecond=0), plan["plan_name"], plan["price"]))
    if not saved:
        # המפתח הוא (מתאמן, תאריך ושעת רכישה), אז שתי רכישות באותה שנייה בדיוק
        # (למשל לחיצה כפולה) נחסמות. הרכישה הראשונה כבר נשמרה.
        return trainee_page("subscription", message="הרכישה כבר נקלטה.")
    return trainee_page("subscription", message=f"רכשת מנוי {plan['plan_name']} בהצלחה!")


@app.route("/health-declaration", methods=["POST"])
def sign_health_declaration():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    db.execute("UPDATE Trainees SET health_declaration_signed = TRUE WHERE trainee_id = %s",
               (session["user_id"],))
    return trainee_page("subscription", message="הצהרת הבריאות נחתמה. תודה!")


# ---------------------------------------------------------------
# כלים משותפים לאימונים: שעות, ימים, חלון ההרשמה
# ---------------------------------------------------------------

DAY_NAMES = ["", "ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]  # 1 = ראשון
MONTH_NAMES = ["", "ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי",
               "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
REGULAR_MAX_PARTICIPANTS = 20   # אימון רגיל: עד 20 משתתפים
WEEKLY_REGULAR_LIMIT = 3        # עד 3 הרשמות פעילות לאימונים רגילים בשבוע
MONTHLY_FREE_SPECIALS = 2       # 2 הרשמות ללא תשלום לאימונים מיוחדים בכל חודש
REGISTRATION_WINDOW = timedelta(days=14)  # אפשר להירשם עד 14 × 24 שעות קדימה
WORKOUT_LENGTH = timedelta(minutes=60)     # משך כל אימון (קבוע, לא שמור בטבלה)


def time_to_text(start_time):
    """MySQL מחזיר עמודת TIME כ-timedelta. הפונקציה הופכת אותה לטקסט כמו 07:00."""
    total_minutes = int(start_time.total_seconds()) // 60
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def workout_start(workout):
    """התאריך והשעה המדויקים שבהם האימון מתחיל (datetime)."""
    return datetime.combine(workout["workout_date"], datetime.min.time()) + workout["start_time"]


def add_display_fields(workout):
    """מוסיף לשורת אימון שדות להצגה: שעה כטקסט, שם היום, תאריך, קיבולת, מקומות פנויים."""
    workout["time_text"] = time_to_text(workout["start_time"])
    workout["end_text"] = time_to_text(workout["start_time"] + WORKOUT_LENGTH)  # שעת סיום
    workout["day_name"] = DAY_NAMES[workout["day_of_week"]]
    workout["date_text"] = workout["workout_date"].strftime("%d.%m.%Y")
    workout["date_iso"] = workout["workout_date"].isoformat()  # לשדות נסתרים בטופס
    workout["is_special"] = workout["special_type_name"] is not None
    # מיוחד: לפי הסוג. רגיל: 20 (המקסימום לא שמור בטבלה, כי הוא קבוע)
    if workout["is_special"]:
        workout["capacity"] = workout["max_participants"]
    else:
        workout["capacity"] = REGULAR_MAX_PARTICIPANTS
    workout["free_places"] = workout["capacity"] - workout["taken"]
    return workout


# שאילתת בסיס לאימונים: פרטי האימון, המאמן, הסוג המיוחד (אם יש) ומספר ההרשמות הפעילות.
# LEFT JOIN כי באימון רגיל אין סוג מיוחד, ובאימון בלי נרשמים אין הרשמות.
WORKOUTS_SQL = """
    SELECT w.day_of_week, w.start_time, w.workout_date, w.special_type_name,
           t.first_name AS trainer_first_name, t.last_name AS trainer_last_name,
           st.difficulty, st.max_participants, st.registration_price,
           COUNT(r.trainee_id) AS taken
    FROM Workouts AS w
    JOIN Trainers AS t ON w.trainer_id = t.trainer_id
    LEFT JOIN SpecialTypes AS st ON w.special_type_name = st.type_name
    LEFT JOIN Registrations AS r
           ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
          AND r.workout_date = w.workout_date AND r.status = 'active'
    {where}
    GROUP BY w.day_of_week, w.start_time, w.workout_date, w.special_type_name,
             t.first_name, t.last_name, st.difficulty, st.max_participants,
             st.registration_price
    ORDER BY w.workout_date, w.start_time
"""


def get_workout(day_of_week, start_time, workout_date):
    """מחזיר אימון אחד לפי המפתח שלו (יום, שעה, תאריך), או None אם אין כזה."""
    sql = WORKOUTS_SQL.format(
        where="WHERE w.day_of_week = %s AND w.start_time = %s AND w.workout_date = %s")
    workout = db.query_one(sql, (day_of_week, start_time, workout_date))
    if workout is None:
        return None
    return add_display_fields(workout)


def read_workout_from_form():
    """קורא את 3 שדות המפתח של האימון מהטופס ומחזיר את האימון (או None)."""
    try:
        day_of_week = int(request.form.get("day_of_week", ""))
        workout_date = date.fromisoformat(request.form.get("workout_date", ""))
    except ValueError:
        return None
    start_time = request.form.get("start_time", "")
    return get_workout(day_of_week, start_time, workout_date)


def workout_description(workout):
    """תיאור קצר של אימון להודעות, למשל:
    אימון רגיל ביום שלישי, 15.12.2026, מ-07:00 עד 08:00, עם ספיר גל"""
    if workout["is_special"]:
        name = f"אימון מיוחד {workout['special_type_name']}"
    else:
        name = "אימון רגיל"
    return (f"{name} ביום {workout['day_name']}, {workout['date_text']}, "
            f"מ-{workout['time_text']} עד {workout['end_text']}, "
            f"עם {workout['trainer_first_name']} {workout['trainer_last_name']}")


def week_range(day):
    """השבוע (ראשון עד שבת) שהיום day נמצא בו. weekday() של Python: שני = 0 ... ראשון = 6."""
    days_since_sunday = (day.weekday() + 1) % 7
    sunday = day - timedelta(days=days_since_sunday)
    return sunday, sunday + timedelta(days=6)


def month_range(day):
    """היום הראשון והאחרון בחודש הקלנדרי של day."""
    last_day = days_in_month(day.year, day.month)
    return day.replace(day=1), day.replace(day=last_day)


def count_free_specials(trainee_id, workout_date):
    """כמה הרשמות פעילות ללא תשלום לאימונים מיוחדים יש למתאמן בחודש של workout_date."""
    first_day, last_day = month_range(workout_date)
    row = db.query_one(
        """SELECT COUNT(*) AS amount
           FROM Registrations AS r
           JOIN Workouts AS w
             ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
            AND r.workout_date = w.workout_date
           WHERE r.trainee_id = %s AND r.status = 'active' AND r.amount_paid = 0
             AND w.special_type_name IS NOT NULL
             AND r.workout_date BETWEEN %s AND %s""",
        (trainee_id, first_day, last_day))
    return row["amount"]


def count_week_regulars(trainee_id, day):
    """כמה הרשמות פעילות לאימונים רגילים יש למתאמן בשבוע (ראשון עד שבת) של day."""
    sunday, saturday = week_range(day)
    row = db.query_one(
        """SELECT COUNT(*) AS amount
           FROM Registrations AS r
           JOIN Workouts AS w
             ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
            AND r.workout_date = w.workout_date
           WHERE r.trainee_id = %s AND r.status = 'active'
             AND w.special_type_name IS NULL
             AND r.workout_date BETWEEN %s AND %s""",
        (trainee_id, sunday, saturday))
    return row["amount"]


def check_registration_rules(trainee_id, workout):
    """בודק את כל כללי ההרשמה לאימון.
    מחזיר (שגיאה, מחיר): אם יש שגיאה - המחיר לא רלוונטי.
    מחיר 0 = הרשמה ללא תשלום."""
    now = datetime.now()

    # 1. מנוי בתוקף ברגע ההרשמה (תקופה פעילה + הצהרת בריאות)
    if not has_valid_subscription(trainee_id):
        return "אפשר להירשם לאימונים רק עם מנוי בתוקף והצהרת בריאות חתומה.", None

    # 2. האימון עוד לא התחיל, והוא בתוך חלון 14 הימים
    start = workout_start(workout)
    if start <= now:
        return "האימון כבר התחיל, ואי אפשר להירשם אליו.", None
    if start > now + REGISTRATION_WINDOW:
        return "אפשר להירשם רק לאימונים ב-14 הימים הקרובים.", None

    # 3. לא נרשם כבר (גם הרשמה שבוטלה חוסמת הרשמה מחדש)
    existing = db.query_one(
        """SELECT status FROM Registrations
           WHERE trainee_id = %s AND day_of_week = %s AND start_time = %s AND workout_date = %s""",
        (trainee_id, workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    if existing and existing["status"] == "active":
        return "כבר נרשמת לאימון הזה.", None
    if existing:
        return "ביטלת את ההרשמה לאימון הזה, ואי אפשר להירשם אליו שוב.", None

    # 4. המנוי מכסה גם את תאריך האימון (ולא רק את יום ההרשמה)
    if not is_date_covered(trainee_id, workout["workout_date"]):
        return ("המנוי שלך מסתיים לפני תאריך האימון. "
                "אפשר לרכוש מנוי נוסף ב\"המנוי שלי\", ואז להירשם."), None

    # 5. יש מקום פנוי
    if workout["free_places"] <= 0:
        return "האימון מלא.", None

    if not workout["is_special"]:
        # 6. אימון רגיל: עד 3 הרשמות פעילות בשבוע של האימון (גם לאימונים שכבר היו)
        sunday, saturday = week_range(workout["workout_date"])
        if count_week_regulars(trainee_id, workout["workout_date"]) >= WEEKLY_REGULAR_LIMIT:
            return (f"כבר יש לך {WEEKLY_REGULAR_LIMIT} הרשמות לאימונים רגילים בשבוע הזה "
                    f"({sunday.strftime('%d.%m')} עד {saturday.strftime('%d.%m')}).", None)
        return None, 0

    # 7. אימון מיוחד: חינם אם יש פחות מ-2 הרשמות חינם פעילות בחודש של האימון
    if count_free_specials(trainee_id, workout["workout_date"]) < MONTHLY_FREE_SPECIALS:
        return None, 0
    return None, workout["registration_price"]


# ---------------------------------------------------------------
# ממשק מתאמן: לוח אימונים, הרשמה, האימונים שלי וביטול
# ---------------------------------------------------------------

@app.route("/schedule")
def schedule():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    status = get_subscription_status(trainee_id)

    # לפי המטלה, הלוח מוצג רק למי שיש לו מנוי בתוקף
    if not status["is_valid"]:
        return render_template("trainee_schedule.html", status=status,
                               message=request.args.get("message"),
                               error=request.args.get("error"))

    days = get_schedule_days(trainee_id)
    first_day = date.today()
    last_day = (datetime.now() + REGISTRATION_WINDOW).date()

    # איזה יום להציג: ?day=YYYY-MM-DD. ברירת מחדל: היום הראשון שיש בו אימון פתוח
    try:
        chosen = date.fromisoformat(request.args.get("day", ""))
    except ValueError:
        chosen = days[0]["date"] if days else first_day
    chosen = min(max(chosen, first_day), last_day)  # לא יוצאים מחלון ההרשמה

    workouts = []
    for day in days:
        if day["date"] == chosen:
            workouts = day["workouts"]

    # לשוניות: 7 הימים של אותו שבוע. יום מחוץ לחלון ההרשמה מוצג בלי קישור
    sunday, saturday = week_range(chosen)
    my_days = [day["date"] for day in days
               if [w for w in day["workouts"] if w["my_status"] == "active"]]
    tabs = []
    for i in range(7):
        day = sunday + timedelta(days=i)
        tabs.append({"day_name": DAY_NAMES[i + 1], "date_text": day.strftime("%d.%m"),
                     "date_iso": day.isoformat(), "is_open": first_day <= day <= last_day,
                     "is_chosen": day == chosen, "is_mine": day in my_days})

    # קישורים לשבוע הקודם והבא, רק אם יש בהם ימים בתוך חלון ההרשמה
    prev_day = (sunday - timedelta(days=1)).isoformat() if sunday > first_day else None
    next_day = (saturday + timedelta(days=1)).isoformat() if saturday < last_day else None
    return render_template("trainee_schedule.html", status=status, workouts=workouts, tabs=tabs,
                           day_name=DAY_NAMES[date_to_day_of_week(chosen)],
                           date_text=chosen.strftime("%d.%m.%Y"),
                           prev_day=prev_day, next_day=next_day,
                           regular_count=count_week_regulars(trainee_id, chosen),
                           regular_limit=WEEKLY_REGULAR_LIMIT,
                           message=request.args.get("message"), error=request.args.get("error"))


def get_schedule_days(trainee_id):
    """האימונים בחלון ההרשמה, מקובצים לפי יום. נקרא רק למתאמן עם מנוי בתוקף."""

    now = datetime.now()
    today = now.date()
    last_day = (now + REGISTRATION_WINDOW).date()
    sql = WORKOUTS_SQL.format(where="WHERE w.workout_date BETWEEN %s AND %s")
    rows = db.query(sql, (today, last_day))

    # ההרשמות של המתאמן באותם ימים, כדי להראות ליד כל אימון אם כבר נרשם
    my_rows = db.query(
        """SELECT day_of_week, start_time, workout_date, status FROM Registrations
           WHERE trainee_id = %s AND workout_date BETWEEN %s AND %s""",
        (trainee_id, today, last_day))
    my_status = {}
    for r in my_rows:
        my_status[(r["workout_date"], r["start_time"])] = r["status"]

    # מקבצים את האימונים לפי תאריך, ומשאירים רק אימונים שבחלון: מעכשיו ועד 14×24 שעות
    days = []
    free_left = {}  # לכל חודש: כמה הרשמות חינם לאימונים מיוחדים נשארו בו
    for workout in rows:
        start = workout_start(workout)
        if start <= now or start > now + REGISTRATION_WINDOW:
            continue
        add_display_fields(workout)
        # באימון מיוחד המחיר תלוי במכסת החינם של החודש שבו האימון מתקיים
        month = workout["workout_date"].month
        if month not in free_left:
            free_left[month] = MONTHLY_FREE_SPECIALS - count_free_specials(trainee_id,
                                                                          workout["workout_date"])
        workout["is_free"] = free_left[month] > 0
        workout["my_status"] = my_status.get((workout["workout_date"], workout["start_time"]))
        if not days or days[-1]["date"] != workout["workout_date"]:
            days.append({"date": workout["workout_date"], "date_text": workout["date_text"],
                         "day_name": workout["day_name"], "workouts": []})
        days[-1]["workouts"].append(workout)

    return days


@app.route("/schedule/register", methods=["POST"])
def register_workout():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    workout = read_workout_from_form()
    if workout is None:
        return trainee_page("schedule", error="האימון לא נמצא.")

    error, price = check_registration_rules(trainee_id, workout)
    if error and workout["free_places"] > 0 and not workout["is_special"] \
            and has_valid_subscription(trainee_id) \
            and is_date_covered(trainee_id, workout["workout_date"]) \
            and count_week_regulars(trainee_id, workout["workout_date"]) >= WEEKLY_REGULAR_LIMIT:
        # המכסה השבועית נגמרה: מסך שמסביר למה אי אפשר להירשם ומה אפשר לעשות
        sunday, saturday = week_range(workout["workout_date"])
        return render_template("trainee_quota.html", workout=workout, limit=WEEKLY_REGULAR_LIMIT,
                               sunday=sunday, saturday=saturday)
    if error:
        return trainee_page("schedule", error=error, day=workout["date_iso"])

    # אימון מיוחד בתשלום: קודם מציגים את המחיר ומבקשים אישור תשלום
    if price > 0 and request.form.get("confirm_payment") != "yes":
        return render_template("trainee_payment.html", kind="workout",
                               workout=workout, price=price,
                               month_name=MONTH_NAMES[workout["workout_date"].month])

    saved = db.insert_unique(
        """INSERT INTO Registrations
               (trainee_id, day_of_week, start_time, workout_date, status, amount_paid)
           VALUES (%s, %s, %s, %s, 'active', %s)""",
        (trainee_id, workout["day_of_week"], workout["start_time"],
         workout["workout_date"], price))
    if not saved:
        # לחיצה כפולה: ההרשמה הראשונה כבר נשמרה
        return trainee_page("schedule", message="ההרשמה כבר נקלטה.", day=workout["date_iso"])

    # ההודעה אומרת בדיוק לאיזה אימון נרשמת
    if price > 0:
        message = f"נרשמת ל{workout_description(workout)}. שילמת {money(price)}."
    else:
        message = f"נרשמת ל{workout_description(workout)}."
    # חוזרים לאותו יום בלוח, ושם האימון כבר מסומן "נרשמת"
    return trainee_page("schedule", message=message, day=workout["date_iso"])


@app.route("/my-workouts")
def my_workouts():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    status = get_subscription_status(trainee_id)
    upcoming, past, cancelled = [], [], []
    if status["is_valid"]:
        upcoming, past, cancelled = get_my_registrations(trainee_id)
    return render_template("trainee_workouts.html", status=status, upcoming=upcoming,
                           past=past, cancelled=cancelled,
                           message=request.args.get("message"), error=request.args.get("error"))


def get_my_registrations(trainee_id):
    """ההרשמות של המתאמן, מחולקות ל-3 רשימות. נקרא רק למתאמן עם מנוי בתוקף."""

    rows = db.query(
        """SELECT r.day_of_week, r.start_time, r.workout_date, r.status, r.amount_paid,
                  w.special_type_name, t.first_name AS trainer_first_name,
                  t.last_name AS trainer_last_name
           FROM Registrations AS r
           JOIN Workouts AS w
             ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
            AND r.workout_date = w.workout_date
           JOIN Trainers AS t ON w.trainer_id = t.trainer_id
           WHERE r.trainee_id = %s
           ORDER BY r.workout_date, r.start_time""",
        (trainee_id,))

    # מחלקים ל-3 רשימות: אימונים קרובים (אפשר לבטל), אימונים שעברו, והרשמות שבוטלו
    now = datetime.now()
    upcoming, past, cancelled = [], [], []
    for r in rows:
        r["time_text"] = time_to_text(r["start_time"])
        r["end_text"] = time_to_text(r["start_time"] + WORKOUT_LENGTH)
        r["day_name"] = DAY_NAMES[r["day_of_week"]]
        r["date_text"] = r["workout_date"].strftime("%d.%m.%Y")
        r["date_iso"] = r["workout_date"].isoformat()
        if r["status"] == "cancelled":
            cancelled.append(r)
        elif workout_start(r) > now:
            upcoming.append(r)
        else:
            past.append(r)
    past.reverse()  # האימון האחרון שהיה מופיע ראשון
    return upcoming, past, cancelled


def trainee_home(trainee_id):
    """דף הבית של המתאמן: סטטוס המנוי, האימונים של השבוע, ושאר ההרשמות בלחיצה."""
    status = get_subscription_status(trainee_id)
    this_week, later = [], []
    if status["is_valid"]:
        saturday = week_range(date.today())[1]
        for r in get_my_registrations(trainee_id)[0]:
            if r["workout_date"] <= saturday:
                this_week.append(r)
            else:
                later.append(r)
    return render_template("trainee_home.html", status=status, this_week=this_week, later=later)


@app.route("/my-workouts/cancel", methods=["POST"])
def cancel_workout():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    # ביטול הרשמה הוא פעולה הקשורה לאימונים, ולכן דורש מנוי בתוקף
    if not has_valid_subscription(trainee_id):
        return trainee_page("my_workouts")

    workout = read_workout_from_form()
    if workout is None:
        return trainee_page("my_workouts", error="האימון לא נמצא.")

    registration = db.query_one(
        """SELECT status, amount_paid FROM Registrations
           WHERE trainee_id = %s AND day_of_week = %s AND start_time = %s AND workout_date = %s""",
        (trainee_id, workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    if registration is None or registration["status"] != "active":
        return trainee_page("my_workouts", error="אין לך הרשמה פעילה לאימון הזה.")
    if workout_start(workout) <= datetime.now():
        return trainee_page("my_workouts", error="אי אפשר לבטל אימון שכבר התחיל.")

    # ביטול מבקש אישור לפני שהוא מתבצע (בלי JavaScript: עמוד אישור נפרד)
    if request.form.get("confirm_cancel") != "yes":
        return render_template("trainee_confirm.html", workout=workout,
                               price=registration["amount_paid"])

    # ביטול לא מוחק את השורה, רק משנה סטטוס (כדי לשמור היסטוריה ולמנוע הרשמה מחדש)
    db.execute(
        """UPDATE Registrations SET status = 'cancelled'
           WHERE trainee_id = %s AND day_of_week = %s AND start_time = %s AND workout_date = %s""",
        (trainee_id, workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    return trainee_page("my_workouts", message=f"ביטלת את ההרשמה ל{workout_description(workout)}.")


# ---------------------------------------------------------------
# ממשק מנהל: עזרים
# ---------------------------------------------------------------

def date_to_day_of_week(day):
    """ממיר תאריך למספר היום שלנו (1 = ראשון ... 7 = שבת).
    ב-Python weekday() מחזיר שני = 0 ... ראשון = 6."""
    return (day.weekday() + 1) % 7 + 1


def get_active_trainers():
    """מאמנים פעילים = מאמנים שלא הוסרו (removal_date ריק)."""
    return db.query("""SELECT trainer_id, first_name, last_name FROM Trainers
                       WHERE removal_date IS NULL ORDER BY first_name, last_name""")


def is_certified(trainer_id, type_name):
    """האם המאמן מוסמך לסוג האימון המיוחד."""
    row = db.query_one("SELECT trainer_id FROM Certifications WHERE trainer_id = %s AND type_name = %s",
                       (trainer_id, type_name))
    return row is not None


def check_trainer_for_workout(trainer_id, special_type_name):
    """בודק שהמאמן מתאים לאימון: פעיל, ובאימון מיוחד גם מוסמך לסוג. מחזיר שגיאה או None."""
    trainer = db.query_one("SELECT removal_date FROM Trainers WHERE trainer_id = %s", (trainer_id,))
    if trainer is None:
        return "המאמן לא נמצא."
    if trainer["removal_date"] is not None:
        return "המאמן הוסר מהסטודיו, ואי אפשר לשבץ אותו לאימונים חדשים."
    if special_type_name and not is_certified(trainer_id, special_type_name):
        return "המאמן לא מוסמך לסוג האימון המיוחד שנבחר."
    return None


# ---------------------------------------------------------------
# ממשק מנהל: אישור משתמשים ופרטי מנויים
# ---------------------------------------------------------------

@app.route("/manager/trainees")
def manager_trainees():
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    pending = db.query(
        """SELECT trainee_id, first_name, last_name, email, phone, registration_date
           FROM Trainees WHERE is_approved = FALSE ORDER BY registration_date""")
    trainees = db.query(
        """SELECT trainee_id, first_name, last_name, email, phone, birth_date,
                  city, street, house_number, health_declaration_signed
           FROM Trainees WHERE is_approved = TRUE ORDER BY first_name, last_name""")
    # לכל מתאמן מחשבים את מצב המנוי שלו היום (אותה פונקציה שמשמשת את המתאמן)
    for t in trainees:
        t["status"] = get_subscription_status(t["trainee_id"])
    return render_template("manager_trainees.html", pending=pending, trainees=trainees,
                           message=request.args.get("message"))


@app.route("/manager/trainees/<trainee_id>/approve", methods=["POST"])
def approve_trainee(trainee_id):
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    db.execute("UPDATE Trainees SET is_approved = TRUE WHERE trainee_id = %s", (trainee_id,))
    return redirect(url_for("manager_trainees", message="המתאמן אושר."))


# ---------------------------------------------------------------
# ממשק מנהל: מאמנים והסמכות
# ---------------------------------------------------------------

@app.route("/manager/trainers", methods=["GET", "POST"])
def manager_trainers():
    if session.get("role") != "manager":
        return redirect(url_for("login"))

    error = None
    form = {}
    if request.method == "POST":
        # הוספת מאמן חדש
        form = {
            "trainer_id": request.form.get("trainer_id", "").strip(),
            "first_name": request.form.get("first_name", "").strip(),
            "last_name": request.form.get("last_name", "").strip(),
            "phone": request.form.get("phone", "").strip(),
            "birth_date": request.form.get("birth_date", ""),
        }
        if "" in form.values():
            error = "יש למלא את כל השדות."
        elif not (form["trainer_id"].isdigit() and len(form["trainer_id"]) == 9):
            error = "תעודת זהות צריכה להיות 9 ספרות."
        elif not is_valid_phone(form["phone"]):
            error = PHONE_ERROR
        elif check_lengths(form):
            error = check_lengths(form)
        elif form["birth_date"] >= date.today().isoformat():
            error = "תאריך הלידה צריך להיות בעבר."
        elif db.query_one("SELECT trainer_id FROM Trainers WHERE trainer_id = %s",
                          (form["trainer_id"],)):
            error = "כבר יש מאמן עם תעודת הזהות הזו."
        else:
            db.insert(
                """INSERT INTO Trainers (trainer_id, first_name, last_name, phone, birth_date)
                   VALUES (%s, %s, %s, %s, %s)""",
                (form["trainer_id"], form["first_name"], form["last_name"],
                 form["phone"], form["birth_date"]))
            return redirect(url_for("manager_trainers",
                                    message="המאמן נוסף. עכשיו אפשר לעדכן את ההסמכות שלו."))

    trainers = db.query(
        """SELECT trainer_id, first_name, last_name, phone, birth_date, removal_date
           FROM Trainers ORDER BY removal_date IS NOT NULL, first_name, last_name""")
    # ההסמכות של כל המאמנים, כדי להציג ליד כל מאמן את הסוגים שלו
    certifications = db.query("SELECT trainer_id, type_name FROM Certifications ORDER BY type_name")
    for t in trainers:
        t["types"] = [c["type_name"] for c in certifications if c["trainer_id"] == t["trainer_id"]]
    return render_template("manager_trainers.html", trainers=trainers, form=form, error=error,
                           message=request.args.get("message"))


@app.route("/manager/trainers/<trainer_id>/remove", methods=["POST"])
def remove_trainer(trainer_id):
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    trainer = db.query_one("SELECT first_name, last_name, removal_date FROM Trainers WHERE trainer_id = %s",
                           (trainer_id,))
    if trainer is None or trainer["removal_date"] is not None:
        return redirect(url_for("manager_trainers", message="המאמן כבר לא פעיל."))

    # הסרה מבקשת אישור לפני שהיא מתבצעת (עמוד אישור, בלי JavaScript)
    if request.form.get("confirm") != "yes":
        return render_template("manager_confirm.html",
                               title="הסרת מאמן",
                               text=f"להסיר את {trainer['first_name']} {trainer['last_name']} מהסטודיו? "
                                    "פרטיו והאימונים שהעביר נשמרים, ואימונים שהוא כבר משובץ אליהם "
                                    "יתקיימו כמתוכנן. אי אפשר יהיה לשבץ אותו לאימונים חדשים.",
                               action=url_for("remove_trainer", trainer_id=trainer_id),
                               back=url_for("manager_trainers"))

    # הסרה לא מוחקת: שומרים את תאריך ההסרה
    db.execute("UPDATE Trainers SET removal_date = %s WHERE trainer_id = %s",
               (date.today(), trainer_id))
    return redirect(url_for("manager_trainers", message="המאמן הוסר מהסטודיו."))


@app.route("/manager/trainers/<trainer_id>/certifications", methods=["GET", "POST"])
def trainer_certifications(trainer_id):
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    trainer = db.query_one("SELECT trainer_id, first_name, last_name, removal_date FROM Trainers "
                           "WHERE trainer_id = %s", (trainer_id,))
    if trainer is None:
        # מאמן שלא קיים: חוזרים לרשימת המאמנים עם הודעה
        return redirect(url_for("manager_trainers", message="המאמן לא נמצא."))
    current = [c["type_name"] for c in
               db.query("SELECT type_name FROM Certifications WHERE trainer_id = %s", (trainer_id,))]

    error = None
    if request.method == "POST":
        all_types = [t["type_name"] for t in db.query("SELECT type_name FROM SpecialTypes")]
        # כל תיבות הסימון שסומנו (רק סוגים שקיימים בטבלה)
        chosen = [t for t in request.form.getlist("types") if t in all_types]
        to_add = [t for t in chosen if t not in current]
        to_remove = [t for t in current if t not in chosen]

        # אי אפשר להסיר הסמכה אם המאמן משובץ לאימון מיוחד עתידי מאותו סוג
        blocked = []
        for type_name in to_remove:
            future = db.query(
                """SELECT workout_date, start_time FROM Workouts
                   WHERE trainer_id = %s AND special_type_name = %s AND workout_date >= %s""",
                (trainer_id, type_name, date.today()))
            for w in future:
                if workout_start(w) > datetime.now():
                    blocked.append(type_name)
                    break
        if blocked:
            error = ("אי אפשר להסיר את ההסמכה ל: " + ", ".join(blocked) +
                     ". המאמן משובץ לאימון עתידי מהסוג הזה. קודם צריך להחליף את המאמן באימון.")
        else:
            for type_name in to_add:
                db.insert("INSERT INTO Certifications (trainer_id, type_name) VALUES (%s, %s)",
                          (trainer_id, type_name))
            for type_name in to_remove:
                db.execute("DELETE FROM Certifications WHERE trainer_id = %s AND type_name = %s",
                           (trainer_id, type_name))
            return redirect(url_for("manager_trainers", message="ההסמכות עודכנו."))

    types = db.query("SELECT type_name FROM SpecialTypes ORDER BY type_name")
    return render_template("manager_certifications.html", trainer=trainer, types=types,
                           current=current, error=error)


# ---------------------------------------------------------------
# ממשק מנהל: סוגי אימונים מיוחדים
# ---------------------------------------------------------------

def read_special_type_form():
    """קורא ובודק את שדות הטופס של סוג מיוחד. מחזיר (נתונים, שגיאה)."""
    form = {
        "type_name": request.form.get("type_name", "").strip(),
        "difficulty": request.form.get("difficulty", ""),
        "max_participants": request.form.get("max_participants", ""),
        "registration_price": request.form.get("registration_price", ""),
    }
    try:
        difficulty = int(form["difficulty"])
        max_participants = int(form["max_participants"])
        price = float(form["registration_price"])
    except ValueError:
        return form, "יש למלא את כל השדות במספרים."
    if form["type_name"] == "":
        return form, "יש למלא שם לסוג האימון."
    if check_lengths(form):
        return form, check_lengths(form)
    if not 1 <= difficulty <= 5:
        return form, "דרגת הקושי צריכה להיות בין 1 ל-5."
    if not 1 <= max_participants <= 20:
        return form, "מספר המשתתפים המרבי צריך להיות בין 1 ל-20."
    if price < 0:
        return form, "המחיר לא יכול להיות שלילי."
    form["difficulty"], form["max_participants"], form["registration_price"] = \
        difficulty, max_participants, price
    return form, None


@app.route("/manager/special-types", methods=["GET", "POST"])
def manager_special_types():
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    error = None
    form = {}
    if request.method == "POST":
        # יצירת סוג חדש
        form, error = read_special_type_form()
        if error is None:
            if db.query_one("SELECT type_name FROM SpecialTypes WHERE type_name = %s",
                            (form["type_name"],)):
                error = "כבר קיים סוג אימון בשם הזה."
            else:
                db.insert(
                    """INSERT INTO SpecialTypes (type_name, difficulty, max_participants, registration_price)
                       VALUES (%s, %s, %s, %s)""",
                    (form["type_name"], form["difficulty"], form["max_participants"],
                     form["registration_price"]))
                return redirect(url_for("manager_special_types",
                                        message="הסוג נוסף. כדי לשבץ אותו צריך מאמן מוסמך."))

    # לכל סוג: כמה מאמנים פעילים מוסמכים אליו
    types = db.query(
        """SELECT st.type_name, st.difficulty, st.max_participants, st.registration_price,
                  COUNT(t.trainer_id) AS trainers_count
           FROM SpecialTypes AS st
           LEFT JOIN Certifications AS c ON c.type_name = st.type_name
           LEFT JOIN Trainers AS t ON t.trainer_id = c.trainer_id AND t.removal_date IS NULL
           GROUP BY st.type_name, st.difficulty, st.max_participants, st.registration_price
           ORDER BY st.difficulty, st.type_name""")
    return render_template("manager_special_types.html", types=types, form=form, error=error,
                           message=request.args.get("message"))


@app.route("/manager/special-types/<type_name>/edit", methods=["GET", "POST"])
def edit_special_type(type_name):
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    special = db.query_one("SELECT type_name, difficulty, max_participants, registration_price "
                           "FROM SpecialTypes WHERE type_name = %s", (type_name,))
    if special is None:
        # סוג שלא קיים: חוזרים לרשימת הסוגים עם הודעה
        return redirect(url_for("manager_special_types", message="סוג האימון לא נמצא."))

    error = None
    if request.method == "POST":
        form, error = read_special_type_form()
        if error is None:
            # אי אפשר להוריד את המקסימום מתחת למספר ההרשמות הפעילות באימון עתידי מהסוג הזה
            rows = db.query(
                """SELECT w.workout_date, w.start_time, COUNT(r.trainee_id) AS taken
                   FROM Workouts AS w
                   JOIN Registrations AS r
                     ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
                    AND r.workout_date = w.workout_date AND r.status = 'active'
                   WHERE w.special_type_name = %s AND w.workout_date >= %s
                   GROUP BY w.day_of_week, w.start_time, w.workout_date""",
                (type_name, date.today()))
            most_taken = 0
            for w in rows:
                if workout_start(w) > datetime.now() and w["taken"] > most_taken:
                    most_taken = w["taken"]
            if form["max_participants"] < most_taken:
                error = (f"יש אימון עתידי מהסוג הזה עם {most_taken} נרשמים, "
                         f"ולכן המקסימום לא יכול להיות נמוך מ-{most_taken}.")
            else:
                # שם הסוג הוא המפתח, ולכן לא משנים אותו (רק קושי, מקסימום ומחיר)
                db.execute(
                    """UPDATE SpecialTypes
                       SET difficulty = %s, max_participants = %s, registration_price = %s
                       WHERE type_name = %s""",
                    (form["difficulty"], form["max_participants"], form["registration_price"],
                     type_name))
                return redirect(url_for("manager_special_types", message="הסוג עודכן."))
        special.update({k: form[k] for k in ("difficulty", "max_participants", "registration_price")})
    return render_template("manager_special_type_edit.html", special=special, error=error)


# ---------------------------------------------------------------
# ממשק מנהל: מחירי מסלולי המנוי
# ---------------------------------------------------------------

@app.route("/manager/plans", methods=["GET", "POST"])
def manager_plans():
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    plans = db.query("SELECT plan_name, duration_months, price FROM SubscriptionPlans "
                     "ORDER BY duration_months")
    error = None
    if request.method == "POST":
        # לכל מסלול יש בטופס שדה מחיר בשם price_<שם המסלול>
        new_prices = {}
        for plan in plans:
            try:
                new_prices[plan["plan_name"]] = float(request.form.get("price_" + plan["plan_name"], ""))
            except ValueError:
                error = "יש להזין מחיר במספרים לכל מסלול."
                break
            if new_prices[plan["plan_name"]] <= 0:
                error = "המחיר צריך להיות גדול מ-0."
                break
        if error is None:
            for plan_name, price in new_prices.items():
                db.execute("UPDATE SubscriptionPlans SET price = %s WHERE plan_name = %s",
                           (price, plan_name))
            return redirect(url_for("manager_plans",
                                    message="המחירים עודכנו. רכישות קודמות נשארות במחיר ששולם."))
    return render_template("manager_plans.html", plans=plans, error=error,
                           message=request.args.get("message"))


# ---------------------------------------------------------------
# ממשק מנהל: לוח אימונים, שיבוץ אימון, החלפת מאמן או סוג
# ---------------------------------------------------------------

@app.route("/manager/workouts", methods=["GET", "POST"])
def manager_workouts():
    if session.get("role") != "manager":
        return redirect(url_for("login"))

    error = None
    form = {}
    if request.method == "POST":
        # שיבוץ אימון חדש: מועד קבוע + תאריך + מאמן (+ סוג, אם המועד מיוחד)
        form = {
            "slot": request.form.get("slot", ""),               # למשל "2|18:00"
            "workout_date": request.form.get("workout_date", ""),
            "trainer_id": request.form.get("trainer_id", ""),
            "special_type_name": request.form.get("special_type_name", ""),
        }
        error = add_workout(form)
        if error is None:
            # הלוח נשאר בשבוע הנוכחי, וההודעה אומרת מה נקבע ומקשרת לשבוע של האימון
            day_of_week, time_text = form["slot"].split("|")
            workout = get_workout(day_of_week, time_text, form["workout_date"])
            return redirect(url_for("manager_workouts", new_date=form["workout_date"],
                                    message=f"נקבע {workout_description(workout)}."))

    # איזה שבוע להציג: ?date=YYYY-MM-DD (ברירת מחדל: השבוע הנוכחי)
    try:
        chosen = date.fromisoformat(request.args.get("date", ""))
    except ValueError:
        chosen = date.today()
    sunday, saturday = week_range(chosen)
    sql = WORKOUTS_SQL.format(where="WHERE w.workout_date BETWEEN %s AND %s")
    workouts = [add_display_fields(w) for w in db.query(sql, (sunday, saturday))]
    now = datetime.now()
    for w in workouts:
        w["is_future"] = workout_start(w) > now

    slots = db.query("SELECT day_of_week, start_time, slot_type FROM FixedSlots "
                     "ORDER BY day_of_week, start_time")
    for s in slots:
        s["time_text"] = time_to_text(s["start_time"])
        s["day_name"] = DAY_NAMES[s["day_of_week"]]
    types = db.query("SELECT type_name FROM SpecialTypes ORDER BY type_name")
    return render_template("manager_workouts.html", workouts=workouts, slots=slots, types=types,
                           trainers=get_active_trainers(), form=form, error=error,
                           sunday=sunday, saturday=saturday,
                           prev_week=(sunday - timedelta(days=7)).isoformat(),
                           next_week=(sunday + timedelta(days=7)).isoformat(),
                           new_date=request.args.get("new_date"),
                           message=request.args.get("message"))


def add_workout(form):
    """בודק ושומר אימון חדש. מחזיר הודעת שגיאה, או None אם נשמר."""
    try:
        day_text, time_text = form["slot"].split("|")
        day_of_week = int(day_text)
        workout_date = date.fromisoformat(form["workout_date"])
    except ValueError:
        return "יש לבחור מועד קבוע ותאריך."

    slot = db.query_one("SELECT day_of_week, start_time, slot_type FROM FixedSlots "
                        "WHERE day_of_week = %s AND start_time = %s", (day_of_week, time_text))
    if slot is None:
        return "המועד הקבוע לא נמצא."
    if date_to_day_of_week(workout_date) != day_of_week:
        return f"התאריך שנבחר הוא לא יום {DAY_NAMES[day_of_week]}."
    start = datetime.combine(workout_date, datetime.min.time()) + slot["start_time"]
    if start <= datetime.now():
        return "אפשר לקבוע אימונים רק לעתיד."

    # מועד רגיל: בלי סוג. מועד מיוחד: חייבים לבחור סוג
    special_type_name = None
    if slot["slot_type"] == "special":
        special_type_name = form["special_type_name"]
        if not special_type_name:
            return "במועד מיוחד צריך לבחור סוג אימון מיוחד."

    error = check_trainer_for_workout(form["trainer_id"], special_type_name)
    if error:
        return error
    saved = db.insert_unique(
        """INSERT INTO Workouts (day_of_week, start_time, workout_date, trainer_id,
                                 manager_id, special_type_name)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (day_of_week, time_text, workout_date, form["trainer_id"], session["user_id"],
         special_type_name))
    if not saved:
        # המפתח (יום, שעה, תאריך) מבטיח לכל היותר אימון אחד במועד קבוע בכל תאריך
        return "כבר נקבע אימון במועד הזה בתאריך הזה."
    return None


@app.route("/manager/workouts/edit", methods=["GET", "POST"])
def edit_workout():
    if session.get("role") != "manager":
        return redirect(url_for("login"))
    # האימון מזוהה לפי 3 שדות המפתח, שמגיעים ב-query string (GET) או בטופס (POST)
    values = request.form if request.method == "POST" else request.args
    try:
        workout = get_workout(int(values.get("day_of_week", "")), values.get("start_time", ""),
                              date.fromisoformat(values.get("workout_date", "")))
    except ValueError:
        workout = None
    if workout is None:
        return redirect(url_for("manager_workouts", message="האימון לא נמצא."))
    if workout_start(workout) <= datetime.now():
        return redirect(url_for("manager_workouts",
                                message="אפשר לשנות רק אימונים עתידיים."))

    current = db.query_one(
        "SELECT trainer_id FROM Workouts WHERE day_of_week = %s AND start_time = %s AND workout_date = %s",
        (workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    error = None
    if request.method == "POST":
        trainer_id = request.form.get("trainer_id", "")
        new_type = workout["special_type_name"]
        if workout["is_special"]:
            new_type = request.form.get("special_type_name", "")
            # שינוי סוג אפשרי רק כל עוד אין לאימון הרשמות פעילות
            if new_type != workout["special_type_name"] and workout["taken"] > 0:
                error = "אי אפשר לשנות את סוג האימון, כי יש לו הרשמות פעילות."
        if error is None:
            error = check_trainer_for_workout(trainer_id, new_type)
        if error is None:
            # שומרים את המנהל שביצע את השינוי (ולא את מי ששיבץ בהתחלה)
            db.execute(
                """UPDATE Workouts SET trainer_id = %s, special_type_name = %s, manager_id = %s
                   WHERE day_of_week = %s AND start_time = %s AND workout_date = %s""",
                (trainer_id, new_type, session["user_id"], workout["day_of_week"],
                 workout["start_time"], workout["workout_date"]))
            return redirect(url_for("manager_workouts", date=workout["date_iso"],
                                    message="האימון עודכן. ההרשמות לאימון נשמרו."))

    types = db.query("SELECT type_name FROM SpecialTypes ORDER BY type_name")
    trainers = get_active_trainers()
    # אם המאמן של האימון הוסר מהסטודיו, הוא לא ברשימה. מציגים את שמו ומבקשים לבחור מחליף
    trainer_removed = current["trainer_id"] not in [t["trainer_id"] for t in trainers]
    return render_template("manager_workout_edit.html", workout=workout, types=types,
                           trainers=trainers, current_trainer=current["trainer_id"],
                           trainer_removed=trainer_removed, error=error)


# ---------------------------------------------------------------
# דוחות מנהל
# ---------------------------------------------------------------

CHART_HEIGHT = 200  # גובה העמודה הגבוהה ביותר בתרשים, ביחידות של ה-SVG


def add_bars(rows, field):
    """מוסיף לכל שורה bar_<שדה> = גובה העמודה שלה בתרשים, ביחס לערך הכי גדול."""
    biggest = max([row[field] for row in rows], default=0)
    for row in rows:
        if biggest > 0:
            row["bar_" + field] = round(CHART_HEIGHT * float(row[field]) / float(biggest))
        else:
            row["bar_" + field] = 0


def make_conclusions(income_rows, registrations, occupancy, trainer_rows):
    """משפט מסקנה והמלצה לכל דוח, מחושבים מהנתונים (ולכן מתעדכנים איתם)."""
    conclusions = {}
    if income_rows:
        best = max(income_rows, key=lambda row: row["total"])
        total = sum(row["total"] for row in income_rows)
        extra = sum(row["extra"] for row in income_rows)
        conclusions["income"] = (
            f"מסקנה: החודש החזק ביותר היה {best['month_text']} עם {money(best['total'])}. "
            f"תשלומים על אימונים מיוחדים הם {round(100 * extra / total)}% מכלל ההכנסות. "
            "המלצה: לפרסם יותר את האימונים המיוחדים, כי יש בהם מקום לגדול.")
    if registrations:
        worst = max(registrations, key=lambda row: row["cancel_percent"])
        conclusions["registrations"] = (
            f"מסקנה: אחוז הביטולים הגבוה ביותר היה ב{worst['month_text']}: {worst['cancel_percent']}%. "
            f"באותו חודש בוטלו {worst['cancelled_count']} מתוך {worst['total']} הרשמות. "
            "המלצה: לבדוק אם הביטולים מתרכזים במועדים מסוימים.")
    if occupancy:
        top, low = occupancy[0], occupancy[-1]
        conclusions["occupancy"] = (
            f"מסקנה: המועד המבוקש ביותר הוא יום {top['day_name']} ב-{top['time_text']} "
            f"({top['average']} משתתפים בממוצע), והמבוקש פחות הוא יום {low['day_name']} "
            f"ב-{low['time_text']} ({low['average']}). "
            "המלצה: להזמין מתאמנים למועד החלש.")
    if trainer_rows:
        busy = trainer_rows[0]
        popular = max(trainer_rows, key=lambda t: t["average"])
        conclusions["trainers"] = (
            f"מסקנה: הכי הרבה אימונים היו עם {busy['name']} ({busy['total']}). "
            f"הממוצע הגבוה ביותר של נרשמים לאימון הוא אצל {popular['name']} ({popular['average']}). "
            f"המלצה: לשקול לשבץ את {popular['name']} לעוד אימונים.")
    return conclusions


def get_held_workouts():
    """כל האימונים שכבר התקיימו (שעת הסיום עברה), עם מספר ההרשמות הפעילות בכל אחד.
    השאילתה מביאה אימונים עד היום, ו-Python מסנן את אלה של היום שעוד לא הסתיימו."""
    rows = db.query(
        """SELECT w.day_of_week, w.start_time, w.workout_date, w.special_type_name,
                  fs.slot_type, t.trainer_id, t.first_name, t.last_name,
                  COUNT(r.trainee_id) AS taken
           FROM Workouts AS w
           JOIN FixedSlots AS fs ON fs.day_of_week = w.day_of_week AND fs.start_time = w.start_time
           JOIN Trainers AS t ON t.trainer_id = w.trainer_id
           LEFT JOIN Registrations AS r
                  ON r.day_of_week = w.day_of_week AND r.start_time = w.start_time
                 AND r.workout_date = w.workout_date AND r.status = 'active'
           WHERE w.workout_date <= %s
           GROUP BY w.day_of_week, w.start_time, w.workout_date, w.special_type_name,
                    fs.slot_type, t.trainer_id, t.first_name, t.last_name""",
        (date.today(),))
    now = datetime.now()
    return [w for w in rows if workout_start(w) + WORKOUT_LENGTH <= now]


@app.route("/manager/reports")
def manager_reports():
    if session.get("role") != "manager":
        return redirect(url_for("login"))

    # --- נתונים כלליים: מנויים פעילים / לא פעילים / ממתינים לאישור ---
    approved = db.query("SELECT trainee_id FROM Trainees WHERE is_approved = TRUE")
    active_count = 0
    for t in approved:
        if has_valid_subscription(t["trainee_id"]):
            active_count += 1
    pending = db.query_one("SELECT COUNT(*) AS amount FROM Trainees WHERE is_approved = FALSE")
    summary = {"active": active_count, "inactive": len(approved) - active_count,
               "pending": pending["amount"]}

    # --- דוח 1: הכנסות לפי חודש (מנויים + תשלומים נוספים על אימונים מיוחדים) ---
    subscription_income = db.query(
        """SELECT YEAR(purchase_datetime) AS year, MONTH(purchase_datetime) AS month,
                  COUNT(*) AS purchases, SUM(amount_paid) AS income
           FROM SubscriptionPurchases
           GROUP BY YEAR(purchase_datetime), MONTH(purchase_datetime)""")
    # תשלום על אימון מיוחד לא מוחזר בביטול, ולכן סופרים גם הרשמות שבוטלו
    extra_income = db.query(
        """SELECT YEAR(workout_date) AS year, MONTH(workout_date) AS month,
                  COUNT(*) AS paid_registrations, SUM(amount_paid) AS income
           FROM Registrations
           WHERE amount_paid > 0
           GROUP BY YEAR(workout_date), MONTH(workout_date)""")
    # מאחדים את שתי הרשימות לפי (שנה, חודש)
    income = {}
    for row in subscription_income:
        key = (row["year"], row["month"])
        income[key] = {"purchases": row["purchases"], "subscriptions": row["income"],
                       "paid_registrations": 0, "extra": 0}
    for row in extra_income:
        key = (row["year"], row["month"])
        if key not in income:
            income[key] = {"purchases": 0, "subscriptions": 0, "paid_registrations": 0, "extra": 0}
        income[key]["paid_registrations"] = row["paid_registrations"]
        income[key]["extra"] = row["income"]
    income_rows = []
    for (year, month) in sorted(income, reverse=True):
        row = income[(year, month)]
        row["month_text"] = f"{MONTH_NAMES[month]} {year}"
        row["total"] = row["subscriptions"] + row["extra"]
        income_rows.append(row)

    # --- דוח 2: הרשמות וביטולים לפי חודש האימון ---
    registrations = db.query(
        """SELECT YEAR(workout_date) AS year, MONTH(workout_date) AS month,
                  SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_count,
                  SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_count,
                  COUNT(*) AS total
           FROM Registrations
           GROUP BY YEAR(workout_date), MONTH(workout_date)
           ORDER BY YEAR(workout_date) DESC, MONTH(workout_date) DESC""")
    for row in registrations:
        row["month_text"] = f"{MONTH_NAMES[row['month']]} {row['year']}"
        row["cancel_percent"] = round(100 * row["cancelled_count"] / row["total"])

    # --- דוח 3 ו-4 מבוססים על אימונים שכבר התקיימו ---
    held = get_held_workouts()

    # דוח 3: תפוסה לפי מועד קבוע (כולל אימונים שאף אחד לא נרשם אליהם)
    slots = {}
    for w in held:
        key = (w["day_of_week"], w["start_time"])
        if key not in slots:
            slots[key] = {"day_name": DAY_NAMES[w["day_of_week"]],
                          "time_text": time_to_text(w["start_time"]),
                          "slot_type": w["slot_type"], "workouts": 0, "participants": 0}
        slots[key]["workouts"] += 1
        slots[key]["participants"] += w["taken"]
    occupancy = list(slots.values())
    for s in occupancy:
        s["average"] = round(s["participants"] / s["workouts"], 1)
    # מהמועד המבוקש ביותר למבוקש פחות
    occupancy.sort(key=lambda s: s["average"], reverse=True)

    # דוח 4: פעילות מאמנים, בהפרדה לאימונים רגילים ומיוחדים
    trainers = {}
    for w in held:
        if w["trainer_id"] not in trainers:
            trainers[w["trainer_id"]] = {"name": f"{w['first_name']} {w['last_name']}",
                                         "regular": 0, "regular_regs": 0,
                                         "special": 0, "special_regs": 0}
        t = trainers[w["trainer_id"]]
        if w["special_type_name"] is None:
            t["regular"] += 1
            t["regular_regs"] += w["taken"]
        else:
            t["special"] += 1
            t["special_regs"] += w["taken"]
    trainer_rows = list(trainers.values())
    for t in trainer_rows:
        t["total"] = t["regular"] + t["special"]
        t["average"] = round((t["regular_regs"] + t["special_regs"]) / t["total"], 1)
    trainer_rows.sort(key=lambda t: t["total"], reverse=True)

    # גבהי העמודות לתרשימים, ומשפטי המסקנה
    add_bars(income_rows, "total")
    add_bars(registrations, "active_count")
    add_bars(occupancy, "average")
    add_bars(trainer_rows, "total")
    conclusions = make_conclusions(income_rows, registrations, occupancy, trainer_rows)

    return render_template("manager_reports.html", conclusions=conclusions,
                           chart_height=CHART_HEIGHT, summary=summary, income_rows=income_rows,
                           registrations=registrations, occupancy=occupancy,
                           trainer_rows=trainer_rows)


# ---------------------------------------------------------------
# שגיאות
# ---------------------------------------------------------------

@app.errorhandler(404)
def invalid_route(e):
    # כתובת שלא קיימת (או פריט שלא נמצא): חוזרים לדף הבית
    return redirect(url_for("homepage"))


@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    # אם יש בעיה בבסיס הנתונים, מציגים הודעה ידידותית במקום שגיאה
    return render_template("error.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
