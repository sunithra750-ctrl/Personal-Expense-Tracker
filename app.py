from flask import (
    Flask, render_template, request, redirect,
    abort, Response, url_for, flash
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.exc import IntegrityError
from sqlalchemy import inspect, text
from decimal import Decimal, InvalidOperation
from datetime import date
import csv
import io
import os
import secrets

app = Flask(__name__)

app.config["SECRET_KEY"] = (
    os.environ.get("SECRET_KEY") or secrets.token_hex(32)
)

app.config["SQLALCHEMY_DATABASE_URI"] = (
    "sqlite:///finance_tracker.db"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db = SQLAlchemy(app)
csrf = CSRFProtect(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"

CATEGORIES = [
    "Food",
    "Travel",
    "Shopping",
    "Education",
    "Salary",
    "Other"
]


# DATABASE MODELS

class User(UserMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )


class Expense(db.Model):

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(100),
        nullable=False
    )

    amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    type = db.Column(
        db.String(10),
        nullable=False,
        default="expense",
        server_default="expense"
    )

    category = db.Column(
        db.String(50),
        nullable=False
    )

    date = db.Column(
        db.String(20),
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )


@login_manager.user_loader
def load_user(user_id):

    return db.session.get(User, int(user_id))


# REGISTER

@app.route("/register", methods=["GET", "POST"])
def signup():

    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip().lower()

        password = request.form.get("password", "")

        confirm_password = request.form.get(
            "confirm_password",
            request.form.get("confirm", "")
        )

        if not 3 <= len(username) <= 100:
            flash("Username must contain 3 to 100 characters.")
            return redirect(url_for("signup"))

        if not 8 <= len(password) <= 128:
            flash("Password must contain 8 to 128 characters.")
            return redirect(url_for("signup"))

        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("signup"))

        if User.query.filter_by(username=username).first():
            flash("Username already exists.")
            return redirect(url_for("signup"))

        user = User(
            username=username,
            password=generate_password_hash(password)
        )

        db.session.add(user)

        try:
            db.session.commit()

        except IntegrityError:
            db.session.rollback()
            flash("Username already exists.")
            return redirect(url_for("signup"))

        flash("Account created successfully. Please login.")

        return redirect(url_for("login"))

    return render_template("register.html")


# LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("home"))

    if request.method == "POST":

        username = request.form.get(
            "username", ""
        ).strip().lower()

        password = request.form.get("password", "")

        user = User.query.filter_by(
            username=username
        ).first()

        if user and check_password_hash(
            user.password, password
        ):

            login_user(user)

            return redirect(url_for("home"))

        flash("Invalid username or password.")

    return render_template("login.html")


# LOGOUT

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    return redirect(url_for("login"))


# DASHBOARD

@app.route("/")
@login_required
def home():

    category = request.args.get("category", "")
    selected_date = request.args.get("date", "")

    all_transactions = Expense.query.filter_by(
        user_id=current_user.id
    ).all()

    total_income = sum(
        (
            item.amount
            for item in all_transactions
            if item.type == "income"
        ),
        Decimal("0.00")
    )

    total_expenses = sum(
        (
            item.amount
            for item in all_transactions
            if item.type == "expense"
        ),
        Decimal("0.00")
    )

    balance = total_income - total_expenses

    query = Expense.query.filter_by(
        user_id=current_user.id
    )

    if category:
        query = query.filter_by(category=category)

    if selected_date:
        query = query.filter_by(date=selected_date)

    expenses = query.order_by(
        Expense.id.desc()
    ).all()

    category_totals = {}

    for expense in expenses:

        if expense.type == "expense":

            category_totals[expense.category] = (
                category_totals.get(
                    expense.category, 0
                ) + float(expense.amount)
            )

    return render_template(
        "index.html",
        expenses=expenses,
        total=total_expenses,
        total_income=total_income,
        total_expenses=total_expenses,
        balance=balance,
        selected_category=category,
        selected_date=selected_date,
        category_totals=category_totals
    )


# VALIDATION

def validate_expense(default_type="expense"):

    name = request.form.get("name", "").strip()

    category = request.form.get("category", "")

    expense_date = request.form.get("date", "")

    transaction_type = request.form.get(
        "type", default_type
    )

    try:

        amount = Decimal(request.form["amount"])

        date.fromisoformat(expense_date)

        if not amount.is_finite():
            abort(400)

        if not 0 < amount <= Decimal("9999999999.99"):
            abort(400)

        if amount != amount.quantize(Decimal("0.01")):
            abort(400)

    except (InvalidOperation, ValueError, KeyError):

        abort(400)

    if not name or len(name) > 100:
        abort(400)

    if category not in CATEGORIES:
        abort(400)

    if transaction_type not in ["income", "expense"]:
        abort(400)

    return (
        name,
        amount,
        category,
        expense_date,
        transaction_type
    )


# ADD TRANSACTION

@app.route("/add", methods=["POST"])
@login_required
def add_expense():

    name, amount, category, expense_date, transaction_type = (
        validate_expense()
    )

    new_expense = Expense(
        name=name,
        amount=amount,
        category=category,
        date=expense_date,
        type=transaction_type,
        user_id=current_user.id
    )

    db.session.add(new_expense)
    db.session.commit()

    flash("Transaction added successfully.")

    return redirect(url_for("home"))


# DELETE TRANSACTION

@app.route("/delete/<int:id>", methods=["POST"])
@login_required
def delete_expense(id):

    expense = Expense.query.filter_by(
        id=id,
        user_id=current_user.id
    ).first_or_404()

    db.session.delete(expense)
    db.session.commit()

    flash("Transaction deleted successfully.")

    return redirect(url_for("home"))


# EDIT TRANSACTION

@app.route("/edit/<int:id>", methods=["GET", "POST"])
@login_required
def edit_expense(id):

    expense = Expense.query.filter_by(
        id=id,
        user_id=current_user.id
    ).first_or_404()

    if request.method == "POST":

        name, amount, category, expense_date, transaction_type = (
            validate_expense(expense.type)
        )

        expense.name = name
        expense.amount = amount
        expense.category = category
        expense.date = expense_date
        expense.type = transaction_type

        db.session.commit()

        flash("Transaction updated successfully.")

        return redirect(url_for("home"))

    return render_template(
        "edit.html",
        expense=expense
    )


# CSV SECURITY

def safe_csv(value):

    value = str(value)

    if value.lstrip().startswith(
        ("=", "+", "-", "@")
    ):

        return "'" + value

    return value


# EXPORT CSV

@app.route("/export")
@login_required
def export_csv():

    expenses = Expense.query.filter_by(
        user_id=current_user.id
    ).all()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "Transaction Name",
        "Amount",
        "Type",
        "Category",
        "Date"
    ])

    for expense in expenses:

        writer.writerow([
            safe_csv(expense.name),
            expense.amount,
            expense.type,
            expense.category,
            expense.date
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=transactions.csv"
        }
    )


# DATABASE INITIALIZATION AND MIGRATION

with app.app_context():

    db.create_all()

    inspector = inspect(db.engine)

    columns = [
        column["name"]
        for column in inspector.get_columns("expense")
    ]

    if "type" not in columns:

        with db.engine.begin() as connection:

            connection.execute(
                text(
                    "ALTER TABLE expense "
                    "ADD COLUMN type VARCHAR(10) "
                    "NOT NULL DEFAULT 'expense'"
                )
            )


# RUN APPLICATION

if __name__ == "__main__":

    app.run(debug=False)