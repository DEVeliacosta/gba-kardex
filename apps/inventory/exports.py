from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def build_stock_workbook(rows):

    workbook = Workbook()

    sheet = workbook.active

    sheet.title = "Existencias"

    headers = [
        "Código almacén",
        "Almacén",
        "Código producto",
        "Producto",
        "Existencia",
        "Unidad",
    ]

    sheet.append(headers)

    for cell in sheet[1]:

        cell.font = Font(
            bold=True,
            color="FFFFFF",
        )

        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="195B46",
        )

    for row in rows:

        sheet.append([
            row["warehouse_code"],
            row["warehouse_name"],
            row["product_code"],
            row["product_name"],
            row["total"],
            row["unit_label"],
        ])

        row_number = sheet.max_row

        for column in (1, 2, 3, 4, 6):

            sheet.cell(
                row=row_number,
                column=column,
            ).data_type = "s"

        sheet.cell(
            row=row_number,
            column=5,
        ).number_format = "#,##0.000"

    widths = {
        "A": 20,
        "B": 28,
        "C": 20,
        "D": 42,
        "E": 18,
        "F": 18,
    }

    for column, width in widths.items():

        sheet.column_dimensions[column].width = (
            width
        )

    sheet.freeze_panes = "A2"

    sheet.auto_filter.ref = sheet.dimensions

    output = BytesIO()

    workbook.save(output)

    return output.getvalue()
