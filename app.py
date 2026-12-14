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
# שגיאות
# ---------------------------------------------------------------

@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    # אם יש בעיה בבסיס הנתונים, מציגים הודעה ידידותית במקום שגיאה
    return render_template("error.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
