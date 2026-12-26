from flask import Flask, render_template, request, redirect, abort
from flask_sqlalchemy import SQLAlchemy
from decimal import Decimal, InvalidOperation
from datetime import date
import csv
import io
from flask import Response

app = Flask(__name__)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///expenses.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    date = db.Column(db.String(20), nullable=False)


@app.route("/")
def home():
    category = request.args.get("category", "")
    selected_date = request.args.get("date", "")

    query = Expense.query

    if category:
        query = query.filter_by(category=category)
    if selected_date:
        query = query.filter_by(date=selected_date)
    expenses = query.order_by(Expense.id.desc()).all()

    total = sum(expense.amount for expense in expenses)
    category_totals = {}

    for expense in expenses:
        category_totals[expense.category] = (
            category_totals.get(expense.category, 0)
            + float(expense.amount)
        )

    return render_template(
        "index.html",
        expenses=expenses,
        total=total,
        selected_category=category,
        selected_date=selected_date,
        category_totals=category_totals
    )


@app.route("/add", methods=["POST"])
def add_expense():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "")
    expense_date = request.form.get("date", "")

    try:
        amount = Decimal(request.form["amount"])
        date.fromisoformat(expense_date)

        if not amount.is_finite() or not 0 < amount <= 9999999999.99:
            abort(400)

    except (InvalidOperation, ValueError, KeyError):
        abort(400)

    if not name or len(name) > 100:
        abort(400)

    if category not in ["Food", "Travel", "Shopping", "Education", "Other"]:
        abort(400)

    new_expense = Expense(
        name=name,
        amount=amount,
        category=category,
        date=expense_date
    )

    db.session.add(new_expense)
    db.session.commit()

    return redirect("/")

@app.route("/delete/<int:id>", methods=["POST"])
def delete_expense(id):
    expense = db.get_or_404(Expense, id)
    db.session.delete(expense)
    db.session.commit()

    return redirect("/")
@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit_expense(id):
    from decimal import Decimal, InvalidOperation
    from datetime import date

    expense = db.get_or_404(Expense, id)

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        expense_date = request.form.get("date", "")

        try:
            amount = Decimal(request.form["amount"])
            date.fromisoformat(expense_date)

            if not amount.is_finite() or amount <= 0:
                return "Invalid amount", 400

        except (InvalidOperation, ValueError, KeyError):
            return "Invalid expense details", 400

        if not name or not category:
            return "Please fill all fields", 400

        expense.name = name
        expense.amount = amount
        expense.category = category
        expense.date = expense_date

        db.session.commit()

        return redirect("/")

    return render_template("edit.html", expense=expense)
with app.app_context():
    db.create_all()

@app.route("/export")
def export_csv():
    expenses = Expense.query.all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Expense Name", "Amount", "Category", "Date"])

    for expense in expenses:
        writer.writerow([
            expense.name,
            expense.amount,
            expense.category,
            expense.date
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=expenses.csv"
        }
    )
if __name__ == "__main__":
    app.run(debug=True)