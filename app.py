# app.py - הקובץ הראשי של אתר FITTAU (Flask).
# כאן מוגדרים כל הדפים (routes) של האתר.
from datetime import date, timedelta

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

    # מתאמן: בודקים מחדש אם מנהל כבר אישר אותו (ייתכן שאושר מאז שהתחבר)
    trainee = db.query_one(
        "SELECT is_approved FROM Trainees WHERE trainee_id = %s",
        (session["user_id"],))
    return render_template("trainee_home.html", is_approved=trainee["is_approved"])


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
# שגיאות
# ---------------------------------------------------------------

@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    # אם יש בעיה בבסיס הנתונים, מציגים הודעה ידידותית במקום שגיאה
    return render_template("error.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
