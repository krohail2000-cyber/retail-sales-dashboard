# Sales Analytics Dashboard

A Flask-based Retail Sales Analytics Dashboard that allows users to upload CSV or Excel sales data, clean the dataset, analyze sales performance, save reports in SQLite, and visualize business insights using interactive charts.

## Features

- Upload CSV and Excel sales files
- Automatic data cleaning
- Column validation and mapping
- Duplicate and invalid row removal
- Sales KPI generation
- SQLite database storage
- Previous report history
- Detailed report view
- Business insights generation
- Interactive sales visualizations
- Download cleaned CSV report
- Delete saved reports
- Responsive iPhone-style glass UI
- Dark green and light green dashboard theme

## Required Dataset Columns

The uploaded file should include these columns:

| Column | Description |
|---|---|
| Date | Sales/order date |
| Product | Product name |
| Category | Product category |
| Quantity | Quantity sold |
| Price | Unit price |
| Region | Sales region/location |

Alternative column names like `Order Date`, `Product Name`, `Qty`, `Unit Price`, `City`, and `Store Location` are also supported.

## Technologies Used

- Python
- Flask
- Pandas
- SQLite
- Plotly
- HTML
- CSS
- JavaScript

## Project Structure

```text
retail-sales-dashboard/
│
├── app.py
├── requirements.txt
├── .gitignore
│
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── plotly.min.js
│
├── templates/
│   ├── index.html
│   └── report_detail.html
│
└── uploads/