from __future__ import annotations

from padc_app.adapters.common import col, load_table, num, txt
from padc_app.domain.models import StorageBin


def load_lagp(path, max_rows=None):
    frame = load_table(path, max_rows)

    warehouse = txt(col(frame, "warehouse_number", "lgnum"))
    storage_type = txt(col(frame, "storage_type", "lgtyp"))
    storage_bin = txt(col(frame, "storage_bin", "lgpla"))
    storage_section = txt(col(frame, "storage_section", "lgber"))
    picking_area = txt(col(frame, "picking_area", "kober"))
    zone = txt(col(frame, "zone", "lzone"))
    x = num(col(frame, "x_coordinate", "xcord"))
    y = num(col(frame, "y_coordinate", "ycord"))
    z = num(col(frame, "z_coordinate", "zcord"))
    maximum_weight = num(col(frame, "maximum_weight", "mgewi"))
    occupied_weight = num(col(frame, "occupied_weight", "gewic"))
    quant_count = num(col(frame, "number_of_quants", "anzqu"))
    removal_block = txt(col(frame, "stock_removal_block", "skzua"))
    putaway_block = txt(col(frame, "putaway_block", "skzue"))

    bins = []
    append = bins.append

    for position in range(len(frame)):
        append(
            StorageBin(
                warehouse.iloc[position],
                storage_type.iloc[position],
                storage_bin.iloc[position],
                storage_section.iloc[position],
                picking_area.iloc[position],
                zone.iloc[position],
                float(x.iloc[position]),
                float(y.iloc[position]),
                float(z.iloc[position]),
                float(maximum_weight.iloc[position]),
                float(occupied_weight.iloc[position]),
                int(quant_count.iloc[position]),
                bool(
                    removal_block.iloc[position]
                    or putaway_block.iloc[position]
                ),
            )
        )

    return bins
