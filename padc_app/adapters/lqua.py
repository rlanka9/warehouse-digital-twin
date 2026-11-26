from __future__ import annotations

from padc_app.adapters.common import col, load_table, num, txt
from padc_app.domain.models import Quant


def load_lqua(path, max_rows=None):
    frame = load_table(path, max_rows)

    warehouse = txt(col(frame, "warehouse_number", "lgnum"))
    quant_number = txt(col(frame, "quant", "lqnum"))
    material = txt(col(frame, "material", "matnr"))
    storage_type = txt(col(frame, "storage_type", "lgtyp"))
    storage_bin = txt(col(frame, "storage_bin", "lgpla"))
    available_stock = num(col(frame, "available_stock", "verme"))
    total_stock = num(col(frame, "total_stock", "gesme"))
    uom = txt(col(frame, "base_unit_of_measure", "meins"))
    weight = num(col(frame, "weight", "gesgw"))
    weight_uom = txt(col(frame, "weight_unit", "gewei"))
    storage_unit = txt(col(frame, "storage_unit", "lenum"))
    picking_area = txt(col(frame, "picking_area", "plpos"))
    hu_indicator = txt(col(frame, "ind_hu_quant", "lqver"))

    quants = []
    append = quants.append

    for position in range(len(frame)):
        append(
            Quant(
                warehouse.iloc[position],
                quant_number.iloc[position],
                material.iloc[position],
                storage_type.iloc[position],
                storage_bin.iloc[position],
                float(available_stock.iloc[position]),
                float(total_stock.iloc[position]),
                uom.iloc[position],
                float(weight.iloc[position]),
                weight_uom.iloc[position],
                storage_unit.iloc[position],
                picking_area.iloc[position],
                hu_indicator.iloc[position],
            )
        )

    return quants
