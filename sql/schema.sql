-- =============================================================
-- FITTAU - Group 21 - יצירת בסיס הנתונים והטבלאות
-- לפי "סכמה טבלאית - גרסה 1" (schema/סכמה טבלאית.md)
-- =============================================================

-- מריצים את הקובץ כשבסיס הנתונים (הסכמה) כבר נבחר: במחשב fittau, בשרת username$fittau.
-- אין כאן CREATE DATABASE / USE, כי בשרת ה-PaaS אין הרשאה ליצור בסיס נתונים בפקודה.
-- מוחקים קודם את הטבלאות אם כבר קיימות (בסדר הפוך לתלויות), כדי שאפשר יהיה להריץ שוב מההתחלה
DROP TABLE IF EXISTS Registrations;
DROP TABLE IF EXISTS Workouts;
DROP TABLE IF EXISTS FixedSlots;
DROP TABLE IF EXISTS Certifications;
DROP TABLE IF EXISTS SpecialTypes;
DROP TABLE IF EXISTS Trainers;
DROP TABLE IF EXISTS SubscriptionPurchases;
DROP TABLE IF EXISTS SubscriptionPlans;
DROP TABLE IF EXISTS Trainees;
DROP TABLE IF EXISTS Managers;

-- 1. מנהלים
CREATE TABLE Managers (
    manager_id   CHAR(9)      NOT NULL,
    first_name   VARCHAR(30)  NOT NULL,
    last_name    VARCHAR(30)  NOT NULL,
    phone        VARCHAR(15)  NOT NULL,
    birth_date   DATE         NOT NULL,
    email        VARCHAR(100) NOT NULL UNIQUE,
    password     VARCHAR(255) NOT NULL,
    PRIMARY KEY (manager_id)
);

-- 2. מתאמנים
CREATE TABLE Trainees (
    trainee_id                CHAR(9)      NOT NULL,
    first_name                VARCHAR(30)  NOT NULL,
    last_name                 VARCHAR(30)  NOT NULL,
    phone                     VARCHAR(15)  NOT NULL,
    birth_date                DATE         NOT NULL,
    email                     VARCHAR(100) NOT NULL UNIQUE,
    password                  VARCHAR(255) NOT NULL,
    city                      VARCHAR(30)  NOT NULL,
    street                    VARCHAR(50)  NOT NULL,
    house_number              VARCHAR(10)  NOT NULL,
    registration_date         DATE         NOT NULL,
    health_declaration_signed BOOLEAN      NOT NULL DEFAULT FALSE,
    is_approved               BOOLEAN      NOT NULL DEFAULT FALSE,
    PRIMARY KEY (trainee_id)
);

-- 3. מסלולי מנוי
CREATE TABLE SubscriptionPlans (
    plan_name       VARCHAR(20)  NOT NULL,
    duration_months INT          NOT NULL,
    price           DECIMAL(8,2) NOT NULL,
    PRIMARY KEY (plan_name)
);

-- 4. רכישות מנוי (ישות חלשה של מתאמן)
CREATE TABLE SubscriptionPurchases (
    trainee_id        CHAR(9)      NOT NULL,
    purchase_datetime DATETIME     NOT NULL,
    plan_name         VARCHAR(20)  NOT NULL,
    amount_paid       DECIMAL(8,2) NOT NULL,
    PRIMARY KEY (trainee_id, purchase_datetime),
    FOREIGN KEY (trainee_id) REFERENCES Trainees(trainee_id),
    FOREIGN KEY (plan_name)  REFERENCES SubscriptionPlans(plan_name)
);

-- 5. מאמנים (removal_date ריק = מאמן פעיל)
CREATE TABLE Trainers (
    trainer_id   CHAR(9)     NOT NULL,
    first_name   VARCHAR(30) NOT NULL,
    last_name    VARCHAR(30) NOT NULL,
    phone        VARCHAR(15) NOT NULL,
    birth_date   DATE        NOT NULL,
    removal_date DATE        NULL,
    PRIMARY KEY (trainer_id)
);

-- 6. סוגי אימונים מיוחדים
CREATE TABLE SpecialTypes (
    type_name          VARCHAR(50)  NOT NULL,
    difficulty         INT          NOT NULL,
    max_participants   INT          NOT NULL,
    registration_price DECIMAL(8,2) NOT NULL,
    PRIMARY KEY (type_name)
);

-- 7. הסמכות (קשר N:M בין מאמן לסוג מיוחד)
CREATE TABLE Certifications (
    trainer_id CHAR(9)     NOT NULL,
    type_name  VARCHAR(50) NOT NULL,
    PRIMARY KEY (trainer_id, type_name),
    FOREIGN KEY (trainer_id) REFERENCES Trainers(trainer_id),
    FOREIGN KEY (type_name)  REFERENCES SpecialTypes(type_name)
);

-- 8. מועדים קבועים (day_of_week: 1 = ראשון ... 7 = שבת)
CREATE TABLE FixedSlots (
    day_of_week INT                       NOT NULL,
    start_time  TIME                      NOT NULL,
    slot_type   ENUM('regular','special') NOT NULL,
    PRIMARY KEY (day_of_week, start_time)
);

-- 9. אימונים (ישות חלשה של מועד קבוע)
--    special_type_name ריק באימון רגיל
CREATE TABLE Workouts (
    day_of_week       INT         NOT NULL,
    start_time        TIME        NOT NULL,
    workout_date      DATE        NOT NULL,
    trainer_id        CHAR(9)     NOT NULL,
    manager_id        CHAR(9)     NOT NULL,
    special_type_name VARCHAR(50) NULL,
    PRIMARY KEY (day_of_week, start_time, workout_date),
    FOREIGN KEY (day_of_week, start_time) REFERENCES FixedSlots(day_of_week, start_time),
    FOREIGN KEY (trainer_id)        REFERENCES Trainers(trainer_id),
    FOREIGN KEY (manager_id)        REFERENCES Managers(manager_id),
    FOREIGN KEY (special_type_name) REFERENCES SpecialTypes(type_name),
    -- היום בשבוע חייב להתאים לתאריך (1 = ראשון)
    CHECK (day_of_week = DAYOFWEEK(workout_date))
);

-- 10. הרשמות (קשר N:M בין מתאמן לאימון)
--     amount_paid = 0 פירושו הרשמה ללא תשלום
CREATE TABLE Registrations (
    trainee_id   CHAR(9)                    NOT NULL,
    day_of_week  INT                        NOT NULL,
    start_time   TIME                       NOT NULL,
    workout_date DATE                       NOT NULL,
    status       ENUM('active','cancelled') NOT NULL DEFAULT 'active',
    amount_paid  DECIMAL(8,2)               NOT NULL DEFAULT 0,
    PRIMARY KEY (trainee_id, day_of_week, start_time, workout_date),
    FOREIGN KEY (trainee_id) REFERENCES Trainees(trainee_id),
    FOREIGN KEY (day_of_week, start_time, workout_date)
        REFERENCES Workouts(day_of_week, start_time, workout_date)
);
