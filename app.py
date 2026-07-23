from flask import Flask, render_template, request, make_response, redirect, url_for
from werkzeug.utils import secure_filename
import os
import pandas as pd
import sqlite3
from datetime import datetime
import plotly.express as px

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"csv", "xlsx"}
DATABASE_NAME = "sales_dashboard.db"

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def init_database():
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS upload_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            uploaded_at TEXT,
            total_revenue REAL,
            total_orders INTEGER,
            total_quantity INTEGER,
            average_order_value REAL,
            best_product TEXT,
            best_category TEXT,
            best_region TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sales_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id INTEGER,
            date TEXT,
            product TEXT,
            category TEXT,
            quantity INTEGER,
            price REAL,
            region TEXT,
            total_sales REAL,
            month TEXT,
            FOREIGN KEY (report_id) REFERENCES upload_reports(id)
        )
    """)

    conn.commit()
    conn.close()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def read_uploaded_file(file_path, filename):
    extension = filename.rsplit(".", 1)[1].lower()

    try:
        if extension == "csv":
            df = pd.read_csv(file_path)
        elif extension == "xlsx":
            df = pd.read_excel(file_path)
        else:
            raise ValueError("Unsupported file type. Please upload CSV or XLSX file only.")

    except pd.errors.EmptyDataError:
        raise ValueError("The uploaded file is empty. Please upload a file with sales data.")

    except Exception:
        raise ValueError("The file could not be read. Please check the file format and try again.")

    if df.empty:
        raise ValueError("The uploaded file has no data rows.")

    return df

def clean_sales_data(df):
    # Clean column names: remove spaces and make lowercase
    df.columns = df.columns.str.strip()

    column_mapping = {
        "date": "Date",
        "order date": "Date",
        "sale date": "Date",

        "product": "Product",
        "product name": "Product",
        "item": "Product",
        "item name": "Product",

        "category": "Category",
        "product category": "Category",

        "quantity": "Quantity",
        "qty": "Quantity",
        "units": "Quantity",
        "units sold": "Quantity",

        "price": "Price",
        "unit price": "Price",
        "selling price": "Price",

        "region": "Region",
        "city": "Region",
        "location": "Region",
        "store location": "Region"
    }

    renamed_columns = {}

    for column in df.columns:
        clean_column = column.strip().lower()
        if clean_column in column_mapping:
            renamed_columns[column] = column_mapping[clean_column]

    df = df.rename(columns=renamed_columns)

    required_columns = ["Date", "Product", "Category", "Quantity", "Price", "Region"]

    missing_columns = []

    for column in required_columns:
        if column not in df.columns:
            missing_columns.append(column)

    if missing_columns:
        raise ValueError(
            "Missing required columns: "
            + ", ".join(missing_columns)
            + ". Required columns are: Date, Product, Category, Quantity, Price, Region."
        )

    before_rows = len(df)

    # Remove completely empty rows
    df = df.dropna(how="all")

    # Remove duplicate rows
    duplicate_count = df.duplicated().sum()
    df = df.drop_duplicates()

    # Remove extra spaces from text columns
    df["Product"] = df["Product"].astype(str).str.strip()
    df["Category"] = df["Category"].astype(str).str.strip()
    df["Region"] = df["Region"].astype(str).str.strip()

    # Convert Date, Quantity, and Price
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["Price"] = pd.to_numeric(df["Price"], errors="coerce")

    # Remove rows with missing important values
    df = df.dropna(subset=["Date", "Product", "Quantity", "Price"])

    # Remove invalid text values
    df = df[df["Product"].str.lower() != "nan"]
    df = df[df["Product"] != ""]

    # Fill optional missing values
    df["Category"] = df["Category"].replace("nan", "Unknown")
    df["Region"] = df["Region"].replace("nan", "Unknown")
    df["Category"] = df["Category"].replace("", "Unknown")
    df["Region"] = df["Region"].replace("", "Unknown")

    # Remove invalid Quantity and Price
    df = df[df["Quantity"] > 0]
    df = df[df["Price"] > 0]

    # Create Total Sales column
    df["Total_Sales"] = df["Quantity"] * df["Price"]

    after_rows = len(df)

    if after_rows == 0:
        raise ValueError("No valid sales rows found after cleaning. Please check Date, Product, Quantity, and Price columns.")

    cleaning_summary = {
        "before_rows": before_rows,
        "after_rows": after_rows,
        "removed_rows": before_rows - after_rows,
        "duplicates_removed": int(duplicate_count)
    }

    return df, cleaning_summary


def analyze_sales_data(df):
    total_revenue = float(df["Total_Sales"].sum())
    total_orders = int(len(df))
    total_quantity = int(df["Quantity"].sum())
    average_order_value = float(total_revenue / total_orders) if total_orders > 0 else 0

    product_sales = (
        df.groupby("Product")["Total_Sales"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
    )

    category_sales = (
        df.groupby("Category")["Total_Sales"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
    )

    region_sales = (
        df.groupby("Region")["Total_Sales"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
    )

    df["Month"] = df["Date"].dt.to_period("M").astype(str)

    best_product = str(product_sales.iloc[0]["Product"])
    best_category = str(category_sales.iloc[0]["Category"])
    best_region = str(region_sales.iloc[0]["Region"])

    analysis_summary = {
        "total_revenue": float(round(total_revenue, 2)),
        "total_orders": int(total_orders),
        "total_quantity": int(total_quantity),
        "average_order_value": float(round(average_order_value, 2)),
        "best_product": best_product,
        "best_category": best_category,
        "best_region": best_region
    }

    return analysis_summary


def save_to_database(df, filename, analysis_summary):
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()

    uploaded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("""
        INSERT INTO upload_reports (
            filename,
            uploaded_at,
            total_revenue,
            total_orders,
            total_quantity,
            average_order_value,
            best_product,
            best_category,
            best_region
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        filename,
        uploaded_at,
        analysis_summary["total_revenue"],
        analysis_summary["total_orders"],
        analysis_summary["total_quantity"],
        analysis_summary["average_order_value"],
        analysis_summary["best_product"],
        analysis_summary["best_category"],
        analysis_summary["best_region"]
    ))

    report_id = cursor.lastrowid

    for _, row in df.iterrows():
        cursor.execute("""
            INSERT INTO sales_records (
                report_id,
                date,
                product,
                category,
                quantity,
                price,
                region,
                total_sales,
                month
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            report_id,
            str(row["Date"].date()),
            str(row["Product"]),
            str(row["Category"]),
            int(row["Quantity"]),
            float(row["Price"]),
            str(row["Region"]),
            float(row["Total_Sales"]),
            str(row["Month"])
        ))

    conn.commit()
    conn.close()

    return report_id


def get_report_history():
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT 
            id,
            filename,
            uploaded_at,
            total_revenue,
            total_orders,
            total_quantity,
            average_order_value,
            best_product,
            best_category,
            best_region
        FROM upload_reports
        ORDER BY id DESC
        LIMIT 10
    """)

    reports = cursor.fetchall()
    conn.close()

    return reports


def get_report_by_id(report_id):
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM upload_reports
        WHERE id = ?
    """, (report_id,))

    report = cursor.fetchone()
    conn.close()

    return report


def get_sales_records_by_report_id(report_id):
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT 
            date,
            product,
            category,
            quantity,
            price,
            region,
            total_sales,
            month
        FROM sales_records
        WHERE report_id = ?
        ORDER BY date ASC
    """, (report_id,))

    records = cursor.fetchall()
    conn.close()

    return records

def get_business_insights(report_id):
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT product, SUM(quantity) AS total_quantity, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY product
        ORDER BY revenue DESC
        LIMIT 1
    """, (report_id,))
    top_product = cursor.fetchone()

    cursor.execute("""
        SELECT product, SUM(quantity) AS total_quantity, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY product
        ORDER BY revenue ASC
        LIMIT 1
    """, (report_id,))
    low_product = cursor.fetchone()

    cursor.execute("""
        SELECT region, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY region
        ORDER BY revenue DESC
        LIMIT 1
    """, (report_id,))
    best_region = cursor.fetchone()

    cursor.execute("""
        SELECT region, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY region
        ORDER BY revenue ASC
        LIMIT 1
    """, (report_id,))
    weak_region = cursor.fetchone()

    cursor.execute("""
        SELECT month, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY month
        ORDER BY revenue DESC
        LIMIT 1
    """, (report_id,))
    best_month = cursor.fetchone()

    cursor.execute("""
        SELECT month, SUM(total_sales) AS revenue
        FROM sales_records
        WHERE report_id = ?
        GROUP BY month
        ORDER BY revenue ASC
        LIMIT 1
    """, (report_id,))
    weak_month = cursor.fetchone()

    conn.close()

    insights = {
        "top_product": top_product,
        "low_product": low_product,
        "best_region": best_region,
        "weak_region": weak_region,
        "best_month": best_month,
        "weak_month": weak_month
    }

    return insights

def get_chart_html(report_id):
    conn = sqlite3.connect(DATABASE_NAME)

    df = pd.read_sql_query("""
        SELECT 
            date,
            product,
            category,
            quantity,
            price,
            region,
            total_sales,
            month
        FROM sales_records
        WHERE report_id = ?
        ORDER BY date ASC
    """, conn, params=(report_id,))

    conn.close()

    if df.empty:
        return None

    df["total_sales"] = pd.to_numeric(df["total_sales"], errors="coerce")
    df = df.dropna(subset=["total_sales"])

    monthly_sales = (
        df.groupby("month")["total_sales"]
        .sum()
        .reset_index()
        .sort_values("month")
    )

    top_products = (
        df.groupby("product")["total_sales"]
        .sum()
        .sort_values(ascending=False)
        .head(5)
        .reset_index()
    )

    category_sales = (
        df.groupby("category")["total_sales"]
        .sum()
        .sort_values(ascending=False)
        .head(7)
        .reset_index()
    )

    region_sales = (
        df.groupby("region")["total_sales"]
        .sum()
        .sort_values(ascending=False)
        .head(7)
        .reset_index()
    )

    top_products_chart = top_products.sort_values("total_sales", ascending=True)
    category_chart = category_sales.sort_values("total_sales", ascending=True)
    region_chart = region_sales.sort_values("total_sales", ascending=True)

    monthly_fig = px.line(
        monthly_sales,
        x="month",
        y="total_sales",
        markers=True,
        title="Monthly Sales Trend"
    )

    product_fig = px.bar(
        top_products_chart,
        x="total_sales",
        y="product",
        orientation="h",
        title="Top Products by Revenue",
        color_discrete_sequence=["#39A443"]
    )

    category_fig = px.bar(
        category_chart,
        x="total_sales",
        y="category",
        orientation="h",
        title="Category-wise Revenue",
        color_discrete_sequence=["#64C956"]
    )

    region_fig = px.bar(
        region_chart,
        x="total_sales",
        y="region",
        orientation="h",
        title="Region-wise Revenue",
        color_discrete_sequence=["#2F8F3A"]
    )

    figures = [monthly_fig, product_fig, category_fig, region_fig]

    for fig in figures:
        fig.update_layout(
            autosize=True,
            paper_bgcolor="rgba(255,255,255,0)",
            plot_bgcolor="rgba(255,255,255,0.18)",
            font=dict(
                family="-apple-system, BlinkMacSystemFont, Segoe UI, Inter, Arial",
                color="#102014",
                size=11
            ),
            title=dict(
                font=dict(size=16, color="#102014"),
                x=0.02,
                xanchor="left"
            ),
            margin=dict(l=82, r=8, t=52, b=38),
            height=335,
            showlegend=False,
            hoverlabel=dict(
                bgcolor="rgba(255,255,255,0.96)",
                bordercolor="rgba(57,164,67,0.25)",
                font=dict(color="#102014", size=11)
            )
        )

        fig.update_xaxes(
            title="",
            showgrid=True,
            gridcolor="rgba(47,143,58,0.12)",
            zeroline=False,
            linecolor="rgba(47,143,58,0.18)",
            tickfont=dict(color="#506652", size=10),
            automargin=True
        )

        fig.update_yaxes(
            title="",
            showgrid=False,
            zeroline=False,
            linecolor="rgba(47,143,58,0.18)",
            tickfont=dict(color="#506652", size=10),
            automargin=True
        )

    monthly_fig.update_layout(
        margin=dict(l=42, r=8, t=52, b=55),
        height=315,
        xaxis_title="Month",
        yaxis_title="Revenue"
    )

    monthly_fig.update_xaxes(
        tickangle=-35,
        tickfont=dict(size=9)
    )

    monthly_fig.update_yaxes(
        tickfont=dict(size=9)
    )

    monthly_fig.update_traces(
        line=dict(color="#39A443", width=3),
        marker=dict(size=7, color="#39A443", line=dict(width=2, color="white")),
        fill="tozeroy",
        fillcolor="rgba(57,164,67,0.13)",
        hovertemplate="<b>Month:</b> %{x}<br><b>Sales:</b> %{y:,.2f}<extra></extra>"
    )

    for fig in [product_fig, category_fig, region_fig]:
        fig.update_traces(
            marker=dict(opacity=0.90, line=dict(width=0)),
            hovertemplate="<b>%{y}</b><br><b>Revenue:</b> %{x:,.2f}<extra></extra>"
        )

    product_fig.update_layout(height=330)
    category_fig.update_layout(height=345)
    region_fig.update_layout(height=360)

    chart_config = {
        "displayModeBar": False,
        "responsive": True
    }

    chart_html = {
    "monthly_sales": monthly_fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config=chart_config,
        default_width="100%",
        default_height="315px"
    ),
    "top_products": product_fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config=chart_config,
        default_width="100%",
        default_height="330px"
    ),
    "category_sales": category_fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config=chart_config,
        default_width="100%",
        default_height="345px"
    ),
    "region_sales": region_fig.to_html(
        full_html=False,
        include_plotlyjs=False,
        config=chart_config,
        default_width="100%",
        default_height="360px"
    )
}

    return chart_html

def delete_report_from_database(report_id):
    conn = sqlite3.connect(DATABASE_NAME)
    cursor = conn.cursor()

    cursor.execute("DELETE FROM sales_records WHERE report_id = ?", (report_id,))
    cursor.execute("DELETE FROM upload_reports WHERE id = ?", (report_id,))

    conn.commit()
    conn.close()

@app.route("/", methods=["GET", "POST"])
def home():
    message = ""
    report_history = get_report_history()

    if request.method == "POST":
        if "sales_file" not in request.files:
            message = "No file selected."
            return render_template(
                "index.html",
                message=message,
                report_history=report_history
            )

        file = request.files["sales_file"]

        if file.filename == "":
            message = "Please choose a file first."
            return render_template(
                "index.html",
                message=message,
                report_history=report_history
            )

        if not allowed_file(file.filename):
            message = "Invalid file type. Please upload CSV or XLSX file only."
            return render_template(
                "index.html",
                message=message,
                report_history=report_history
            )

        try:
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(file_path)

            df = read_uploaded_file(file_path, filename)
            cleaned_df, cleaning_summary = clean_sales_data(df)
            analysis_summary = analyze_sales_data(cleaned_df)
            saved_report_id = save_to_database(cleaned_df, filename, analysis_summary)

            return redirect(url_for("report_detail", report_id=saved_report_id))

        except Exception as e:
            message = f"Error: {e}"
            return render_template(
                "index.html",
                message=message,
                report_history=report_history
            )

    return render_template(
        "index.html",
        message=message,
        report_history=report_history
    )


@app.route("/report/<int:report_id>")
def report_detail(report_id):
    report = get_report_by_id(report_id)
    records = get_sales_records_by_report_id(report_id)
    insights = get_business_insights(report_id)
    charts = get_chart_html(report_id)

    if report is None:
        return "Report not found."

    return render_template(
        "report_detail.html",
        report=report,
        records=records,
        insights=insights,
        charts=charts
    )

@app.route("/report/<int:report_id>/download")
def download_report(report_id):
    report = get_report_by_id(report_id)

    if report is None:
        return "Report not found."

    conn = sqlite3.connect(DATABASE_NAME)

    df = pd.read_sql_query("""
        SELECT 
            date AS Date,
            product AS Product,
            category AS Category,
            quantity AS Quantity,
            price AS Price,
            region AS Region,
            total_sales AS Total_Sales,
            month AS Month
        FROM sales_records
        WHERE report_id = ?
        ORDER BY date ASC
    """, conn, params=(report_id,))

    conn.close()

    csv_data = df.to_csv(index=False)

    response = make_response(csv_data)
    response.headers["Content-Disposition"] = f"attachment; filename=report_{report_id}_cleaned_sales.csv"
    response.headers["Content-Type"] = "text/csv"

    return response

@app.route("/report/<int:report_id>/delete", methods=["POST"])
def delete_report(report_id):
    delete_report_from_database(report_id)
    return redirect(url_for("home"))

init_database()

if __name__ == "__main__":
    init_database()
    app.run(debug=True)