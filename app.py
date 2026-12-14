# app.py - הקובץ הראשי של אתר FITTAU (Flask).
# בשלב הזה: דף בית אחד שמראה שהאתר עובד ומחובר לבסיס הנתונים.
import mysql.connector
from flask import Flask, render_template

import db
import config  # קובץ ההגדרות עם פרטי בסיס הנתונים (לא נשמר ב-GitHub)

app = Flask(__name__)
app.config["DB_CONFIG"] = config.DB_CONFIG
db.init_app(app)


@app.route("/")
def homepage():
    # שאילתת בדיקה: כמה מתאמנים יש בבסיס הנתונים
    row = db.query_one("SELECT COUNT(*) AS trainees FROM Trainees")
    return render_template("index.html", trainees=row["trainees"])


@app.errorhandler(mysql.connector.Error)
def handle_db_error(e):
    # אם אין חיבור לבסיס הנתונים, מציגים הודעה ידידותית במקום שגיאה
    return render_template("error.html"), 500


if __name__ == "__main__":
    app.run(debug=True)
