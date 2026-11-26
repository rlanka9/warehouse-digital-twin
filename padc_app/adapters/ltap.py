from __future__ import annotations

import pandas as pd

from padc_app.adapters.common import col, dt, load_table, num, txt
from padc_app.domain.models import WarehouseEvent


def load_ltap(path, max_rows=None):
    frame = load_table(path, max_rows)

    warehouse = txt(col(frame, "warehouse_number", "lgnum"))
    transfer_order = txt(col(frame, "transfer_order_number", "tanum"))
    item = txt(col(frame, "transfer_order_item", "tapos"))
    material = txt(col(frame, "material", "matnr"))
    source_type = txt(col(frame, "source_storage_type", "vltyp"))
    source_bin = txt(col(frame, "source_storage_bin", "vlpla"))
    destination_type = txt(
        col(frame, "dest_storage_type", "destination_storage_type", "nltyp")
    )
    destination_bin = txt(
        col(frame, "dest_storage_bin", "destination_storage_bin", "nlpla")
    )
    quantity = num(
        col(
            frame,
            "source_actual_qty",
            "source_target_qty",
            "actual_qty_dest",
            "dest_target_quantity",
            "vistm",
            "vsolm",
            "nistm",
            "nsolm",
        )
    )
    uom = txt(col(frame, "base_unit_of_measure", "altme"))
    timestamp = dt(
        col(frame, "confirmation_date", "qdatu"),
        col(frame, "confirmation_time", "qzeit"),
    )
    user = txt(col(frame, "user", "qname"))
    quant = txt(col(frame, "quant", "lqnum"))
    source_storage_unit = txt(col(frame, "source_storage_unit", "lenum"))
    destination_storage_unit = txt(
        col(frame, "dest_storage_unit", "destination_storage_unit", "nlenr")
    )
    handling_unit = txt(col(frame, "handling_unit", "venum"))
    picking_area = txt(col(frame, "picking_area", "vlber"))
    material_description = txt(col(frame, "material_description", "maktx"))
    weight = num(col(frame, "to_item_weight", "weight", "brgew"))
    weight_uom = txt(col(frame, "to_item_weight_uom", "weight_unit", "gewei"))

    events = []
    append = events.append

    for position in range(len(frame)):
        parsed_timestamp = timestamp.iloc[position]
        append(
            WarehouseEvent(
                warehouse.iloc[position],
                transfer_order.iloc[position],
                item.iloc[position],
                material.iloc[position],
                source_type.iloc[position],
                source_bin.iloc[position],
                destination_type.iloc[position],
                destination_bin.iloc[position],
                float(quantity.iloc[position]),
                uom.iloc[position],
                None
                if pd.isna(parsed_timestamp)
                else parsed_timestamp.to_pydatetime(),
                user.iloc[position],
                quant.iloc[position],
                source_storage_unit.iloc[position],
                destination_storage_unit.iloc[position],
                handling_unit.iloc[position],
                picking_area.iloc[position],
                material_description.iloc[position],
                float(weight.iloc[position]),
                weight_uom.iloc[position],
            )
        )

    return events
