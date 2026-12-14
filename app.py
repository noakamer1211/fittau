# app.py - הקובץ הראשי של אתר FITTAU (Flask).
# כאן מוגדרים כל הדפים (routes) של האתר.
import calendar
from datetime import date, datetime, timedelta

import mysql.connector
from flask import Flask, redirect, render_template, request, session, url_for
from flask_session import Session

import db
import config  # קובץ ההגדרות עם פרטי בסיס הנתונים (לא נשמר ב-GitHub)

app = Flask(__name__)
app.config["DB_CONFIG"] = config.DB_CONFIG
db.init_app(app)

# הגדרות Session כמו בתרגול 5: המשתמש המחובר נשמר בקבצים בתיקייה flask_session
app.config.update(
    SESSION_TYPE="filesystem",
    SESSION_FILE_DIR="flask_session",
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
    # מי שלא מחובר עובר לדף ההתחברות
    if not session.get("user_id"):
        return redirect(url_for("login"))

    if session["role"] == "manager":
        return render_template("manager_home.html")

    # מתאמן: מציגים את מצב המנוי שלו
    return render_template("trainee_home.html",
                           status=get_subscription_status(session["user_id"]))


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
    return redirect(url_for("login"))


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
                                   health_signed=health_signed)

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

    return render_template("register.html", form={}, health_signed=False)


def check_registration(form):
    """בודק את פרטי הרישום. מחזיר הודעת שגיאה, או None אם הכול תקין."""
    for value in form.values():
        if value == "":
            return "יש למלא את כל השדות."
    if not (form["trainee_id"].isdigit() and len(form["trainee_id"]) == 9):
        return "תעודת זהות צריכה להיות 9 ספרות."
    if len(form["password"]) < 6:
        return "הסיסמה צריכה להיות באורך 6 תווים לפחות."
    if form["birth_date"] >= date.today().isoformat():
        return "תאריך הלידה צריך להיות בעבר."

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

def add_months(start, months):
    """מחזיר את התאריך שנמצא months חודשים אחרי start (למשל 15.01 + 1 = 15.02).
    אם אין יום כזה בחודש (למשל 31.01 + 1), לוקחים את היום האחרון בחודש."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]  # כמה ימים יש בחודש הזה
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


def next_start_date(trainee_id):
    """מאיזה תאריך יתחיל מנוי שיירכש עכשיו."""
    periods = get_subscription_periods(trainee_id)
    today = date.today()
    if periods and periods[-1]["end"] >= today:
        return periods[-1]["end"] + timedelta(days=1)
    return today


@app.route("/subscription")
def subscription():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]
    plans = db.query("SELECT plan_name, duration_months, price FROM SubscriptionPlans "
                     "ORDER BY duration_months")
    # מחשבים לכל מסלול מתי יתחיל ויסתיים אם יירכש עכשיו, כדי להציג למתאמן
    start = next_start_date(trainee_id)
    for plan in plans:
        plan["start"] = start
        plan["end"] = add_months(start, plan["duration_months"]) - timedelta(days=1)
    return render_template("subscription.html",
                           status=get_subscription_status(trainee_id),
                           plans=plans,
                           message=request.args.get("message"),
                           error=request.args.get("error"))


@app.route("/subscription/buy", methods=["POST"])
def buy_subscription():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    # רק מתאמן שמנהל אישר יכול לרכוש מנוי
    trainee = db.query_one("SELECT is_approved FROM Trainees WHERE trainee_id = %s",
                           (trainee_id,))
    if not trainee["is_approved"]:
        return redirect(url_for("subscription",
                                error="אי אפשר לרכוש מנוי לפני אישור מנהל."))

    plan = db.query_one("SELECT plan_name, price FROM SubscriptionPlans WHERE plan_name = %s",
                        (request.form.get("plan_name"),))
    if plan is None:
        return redirect(url_for("subscription", error="מסלול לא קיים."))

    # הסכום ששולם = המחיר של המסלול ברגע הרכישה (נשמר גם אם המחיר ישתנה אחר כך)
    try:
        db.insert(
            """INSERT INTO SubscriptionPurchases (trainee_id, purchase_datetime, plan_name, amount_paid)
               VALUES (%s, %s, %s, %s)""",
            (trainee_id, datetime.now().replace(microsecond=0), plan["plan_name"], plan["price"]))
    except mysql.connector.IntegrityError:
        # המפתח הוא (מתאמן, תאריך ושעת רכישה), אז שתי רכישות באותה שנייה בדיוק
        # (למשל לחיצה כפולה) נחסמות. הרכישה הראשונה כבר נשמרה.
        return redirect(url_for("subscription", message="הרכישה כבר נקלטה."))
    return redirect(url_for("subscription",
                            message=f"רכשת מנוי {plan['plan_name']} בהצלחה!"))


@app.route("/health-declaration", methods=["POST"])
def sign_health_declaration():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    db.execute("UPDATE Trainees SET health_declaration_signed = TRUE WHERE trainee_id = %s",
               (session["user_id"],))
    return redirect(url_for("subscription", message="הצהרת הבריאות נחתמה. תודה!"))


# ---------------------------------------------------------------
# כלים משותפים לאימונים: שעות, ימים, חלון ההרשמה
# ---------------------------------------------------------------

DAY_NAMES = ["", "ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]  # 1 = ראשון
REGULAR_MAX_PARTICIPANTS = 20   # אימון רגיל: עד 20 משתתפים
WEEKLY_REGULAR_LIMIT = 3        # עד 3 הרשמות פעילות לאימונים רגילים בשבוע
MONTHLY_FREE_SPECIALS = 2       # 2 הרשמות ללא תשלום לאימונים מיוחדים בכל חודש
REGISTRATION_WINDOW = timedelta(days=14)  # אפשר להירשם עד 14 × 24 שעות קדימה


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


def week_range(day):
    """השבוע (ראשון עד שבת) שהיום day נמצא בו. weekday() של Python: שני = 0 ... ראשון = 6."""
    days_since_sunday = (day.weekday() + 1) % 7
    sunday = day - timedelta(days=days_since_sunday)
    return sunday, sunday + timedelta(days=6)


def month_range(day):
    """היום הראשון והאחרון בחודש הקלנדרי של day."""
    last_day = calendar.monthrange(day.year, day.month)[1]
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

    # 4. יש מקום פנוי
    if workout["free_places"] <= 0:
        return "האימון מלא.", None

    if not workout["is_special"]:
        # 5. אימון רגיל: עד 3 הרשמות פעילות בשבוע של האימון (גם לאימונים שכבר היו)
        sunday, saturday = week_range(workout["workout_date"])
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
        if row["amount"] >= WEEKLY_REGULAR_LIMIT:
            return (f"כבר יש לך {WEEKLY_REGULAR_LIMIT} הרשמות לאימונים רגילים בשבוע הזה "
                    f"({sunday.strftime('%d.%m')} עד {saturday.strftime('%d.%m')}).", None)
        return None, 0

    # 6. אימון מיוחד: חינם אם יש פחות מ-2 הרשמות חינם פעילות בחודש של האימון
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

    # בלי מנוי בתוקף לא רואים את הלוח (אבל אפשר להיכנס ל"האימונים שלי")
    if not has_valid_subscription(trainee_id):
        return render_template("trainee_schedule.html", has_subscription=False, days=[],
                               error=request.args.get("error"))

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
    for workout in rows:
        start = workout_start(workout)
        if start <= now or start > now + REGISTRATION_WINDOW:
            continue
        add_display_fields(workout)
        workout["my_status"] = my_status.get((workout["workout_date"], workout["start_time"]))
        if not days or days[-1]["date"] != workout["workout_date"]:
            days.append({"date": workout["workout_date"], "date_text": workout["date_text"],
                         "day_name": workout["day_name"], "workouts": []})
        days[-1]["workouts"].append(workout)

    free_left = MONTHLY_FREE_SPECIALS - count_free_specials(trainee_id, today)
    return render_template("trainee_schedule.html", has_subscription=True, days=days,
                           free_left=max(free_left, 0),
                           message=request.args.get("message"),
                           error=request.args.get("error"))


@app.route("/schedule/register", methods=["POST"])
def register_workout():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    workout = read_workout_from_form()
    if workout is None:
        return redirect(url_for("schedule", error="האימון לא נמצא."))

    error, price = check_registration_rules(trainee_id, workout)
    if error:
        return redirect(url_for("schedule", error=error))

    # אימון מיוחד בתשלום: קודם מציגים את המחיר ומבקשים אישור תשלום
    if price > 0 and request.form.get("confirm_payment") != "yes":
        return render_template("trainee_confirm.html", action="register",
                               workout=workout, price=price)

    try:
        db.insert(
            """INSERT INTO Registrations
                   (trainee_id, day_of_week, start_time, workout_date, status, amount_paid)
               VALUES (%s, %s, %s, %s, 'active', %s)""",
            (trainee_id, workout["day_of_week"], workout["start_time"],
             workout["workout_date"], price))
    except mysql.connector.IntegrityError:
        # לחיצה כפולה: ההרשמה הראשונה כבר נשמרה
        return redirect(url_for("my_workouts", message="ההרשמה כבר נקלטה."))

    if price > 0:
        message = f"נרשמת לאימון ושילמת {price} ₪."
    else:
        message = "נרשמת לאימון בהצלחה!"
    return redirect(url_for("my_workouts", message=message))


@app.route("/my-workouts")
def my_workouts():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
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
        (session["user_id"],))

    # מחלקים ל-3 רשימות: אימונים קרובים (אפשר לבטל), אימונים שעברו, והרשמות שבוטלו
    now = datetime.now()
    upcoming, past, cancelled = [], [], []
    for r in rows:
        r["time_text"] = time_to_text(r["start_time"])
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
    return render_template("trainee_workouts.html", upcoming=upcoming, past=past,
                           cancelled=cancelled,
                           message=request.args.get("message"),
                           error=request.args.get("error"))


@app.route("/my-workouts/cancel", methods=["POST"])
def cancel_workout():
    if session.get("role") != "trainee":
        return redirect(url_for("login"))
    trainee_id = session["user_id"]

    workout = read_workout_from_form()
    if workout is None:
        return redirect(url_for("my_workouts", error="האימון לא נמצא."))

    registration = db.query_one(
        """SELECT status, amount_paid FROM Registrations
           WHERE trainee_id = %s AND day_of_week = %s AND start_time = %s AND workout_date = %s""",
        (trainee_id, workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    if registration is None or registration["status"] != "active":
        return redirect(url_for("my_workouts", error="אין לך הרשמה פעילה לאימון הזה."))
    if workout_start(workout) <= datetime.now():
        return redirect(url_for("my_workouts", error="אי אפשר לבטל אימון שכבר התחיל."))

    # ביטול מבקש אישור לפני שהוא מתבצע (בלי JavaScript: עמוד אישור נפרד)
    if request.form.get("confirm_cancel") != "yes":
        return render_template("trainee_confirm.html", action="cancel", workout=workout,
                               price=registration["amount_paid"])

    # ביטול לא מוחק את השורה, רק משנה סטטוס (כדי לשמור היסטוריה ולמנוע הרשמה מחדש)
    db.execute(
        """UPDATE Registrations SET status = 'cancelled'
           WHERE trainee_id = %s AND day_of_week = %s AND start_time = %s AND workout_date = %s""",
        (trainee_id, workout["day_of_week"], workout["start_time"], workout["workout_date"]))
    return redirect(url_for("my_workouts", message="ההרשמה בוטלה."))


# ---------------------------------------------------------------
# שגיאות
# ---------------------------------------------------------------

@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    # אם יש בעיה בבסיס הנתונים, מציגים הודעה ידידותית במקום שגיאה
    return render_template("error.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
